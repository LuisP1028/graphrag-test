"""Integration tests for SQLite WAL persistence, FastAPI endpoints, fail-fast 503/409/422, and 1x repair."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from graphrag_kl.api.app import create_app
from graphrag_kl.config import Settings
from graphrag_kl.domain.models import ActiveSnapshot
from graphrag_kl.ingest.taxonomy_loader import TaxonomyBundle
from graphrag_kl.rag.embeddings import EmbeddingService
from graphrag_kl.rag.llm import LLMService
from graphrag_kl.store.sqlite_store import SqliteStore


class _FakeEmbedService(EmbeddingService):
    def __init__(self) -> None:
        super().__init__("sentence-transformers/all-MiniLM-L6-v2")
        self.lifecycle.mark_ready(load_ms=1.0, device="cpu")

    def load(self) -> None:
        self.lifecycle.mark_ready(load_ms=1.0, device="cpu")

    def encode(self, texts: list[str]) -> np.ndarray:
        self.lifecycle.require_ready()
        out = np.ones((len(texts), 8), dtype=np.float32)
        return out / np.linalg.norm(out, axis=1, keepdims=True)


class _StubTokenizer:
    def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=True):
        del tokenize, add_generation_prompt
        return "\n".join(m["content"] for m in messages)

    def encode(self, text, add_special_tokens=False):
        del add_special_tokens
        return text.split()


class _FakeLLMService(LLMService):
    def __init__(self, responses: list[str], *, fail: bool = False) -> None:
        super().__init__("Qwen/Qwen2.5-0.5B-Instruct", device_setting="cpu")
        self._responses = list(responses)
        self._tokenizer = _StubTokenizer()
        self.calls = 0
        if fail:
            self.lifecycle.mark_failed("Simulated offline HF model failure")
        else:
            self.lifecycle.mark_ready(load_ms=1.0, device="cpu")

    def load(self) -> None:
        pass

    def generate(self, messages, *, max_new_tokens=None) -> str:
        del messages, max_new_tokens
        self.lifecycle.require_ready()
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        return self._responses[idx]


def _seed_store(db_path: Path, snap: ActiveSnapshot) -> SqliteStore:
    store = SqliteStore(db_path)
    store.open()
    store.commit_run(
        run_id=snap.run_id,
        created_at=snap.created_at,
        constituents=snap.constituents,
        companies=snap.companies,
        exclusions=snap.exclusions,
        failures=snap.failures,
        resolved_count=len(snap.companies),
        fetched_count=len(snap.companies),
        stale_count=0,
        failed_count=0,
    )
    return store


def test_empty_db_returns_409_and_healthy_status(tmp_path: Path, taxonomy: TaxonomyBundle) -> None:
    db_path = tmp_path / "empty.sqlite"
    cfg = Settings(
        data_dir=tmp_path,
        db_path=db_path,
        frontend_dist_dir=tmp_path,
        device="cpu",
        skip_model_warmup=True,
    )
    app = create_app(
        cfg,
        embed_service=_FakeEmbedService(),
        llm_service=_FakeLLMService(["ok"]),
        taxonomy=taxonomy,
    )
    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["snapshot_ready"] is False

        g = client.get("/api/graph")
        assert g.status_code == 409
        assert g.json()["error"]["code"] == "no_snapshot"

        m = client.get("/api/methodology")
        assert m.status_code == 200
        assert "terms" in m.json()


def test_seeded_graph_query_repair_and_503_failfast(
    tmp_path: Path,
    sample_snapshot: ActiveSnapshot,
    taxonomy: TaxonomyBundle,
) -> None:
    db_path = tmp_path / "seeded.sqlite"
    store = _seed_store(db_path, sample_snapshot)
    cfg = Settings(
        data_dir=tmp_path,
        db_path=db_path,
        frontend_dist_dir=tmp_path,
        device="cpu",
        skip_model_warmup=True,
    )

    # Pass 1 omits minus sign ($28.72B), triggering bounded 1x repair to clean Pass 2
    llm_repair = _FakeLLMService(
        [
            "Oracle (ORCL) has FCF $28.72B [T:ORCL].",
            "Intel (INTC) has Net Income -$12.03B and FCF $3.77B [T:INTC]. Oracle (ORCL) has Net Income $18.92B and FCF -$28.72B [T:ORCL].",
        ]
    )
    app = create_app(
        cfg,
        embed_service=_FakeEmbedService(),
        llm_service=llm_repair,
        store=store,
        taxonomy=taxonomy,
    )
    with TestClient(app) as client:
        g = client.get("/api/graph")
        assert g.status_code == 200
        assert g.json()["counts"]["total_companies"] == 8

        # Empty query rejected with 422
        bad_q = client.post("/api/query", json={"question": "   "})
        assert bad_q.status_code == 422
        assert bad_q.json()["error"]["code"] == "invalid_query"

        # Unknown entity honest short-circuit (llm_invoked=False)
        unk = client.post("/api/query", json={"question": "What is AAPL's Kalecki-Levy balance?"})
        assert unk.status_code == 200
        assert unk.json()["llm_invoked"] is False
        assert unk.json()["subgraph"]["insufficient_context"] is True

        # Valid query runs 1x repair cleanly
        ok = client.post(
            "/api/query",
            json={"question": "Compare INTC and ORCL under GAAP profitability and Kalecki-Levy cash flow."},
        )
        assert ok.status_code == 200
        data = ok.json()
        assert llm_repair.calls == 2
        assert data["grounding"]["repair_attempted"] is True
        assert data["grounding"]["status"] == "ok"
        assert set(data["grounding"]["cited_ids"]) == {"T:INTC", "T:ORCL"}

    # Failed model surfaces HTTP 503 model_unavailable (no silent canned fallback)
    store2 = SqliteStore(db_path)
    app_fail = create_app(
        cfg,
        embed_service=_FakeEmbedService(),
        llm_service=_FakeLLMService([], fail=True),
        store=store2,
        taxonomy=taxonomy,
    )
    with TestClient(app_fail) as client_fail:
        res_503 = client_fail.post("/api/query", json={"question": "Compare INTC and ORCL."})
        assert res_503.status_code == 503
        assert res_503.json()["error"]["code"] == "model_unavailable"
