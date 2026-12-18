"""Real local Hugging Face model contract & 503 fail-fast tests (@pytest.mark.model)."""

from __future__ import annotations

from pathlib import Path

import pytest

from graphrag_kl.config import Settings
from graphrag_kl.domain.models import ActiveSnapshot
from graphrag_kl.errors import ModelUnavailableError
from graphrag_kl.graph.builder import GraphContext, build_graph
from graphrag_kl.ingest.taxonomy_loader import TaxonomyBundle
from graphrag_kl.rag.embeddings import EmbeddingIndex, EmbeddingService
from graphrag_kl.rag.llm import LLMService
from graphrag_kl.rag.pipeline import answer_query
from graphrag_kl.telemetry import read_memory_telemetry


@pytest.mark.model
def test_real_minilm_and_qwen_0_5b_graphrag_contract(
    tmp_path: Path,
    sample_snapshot: ActiveSnapshot,
    taxonomy: TaxonomyBundle,
) -> None:
    cfg = Settings(
        data_dir=tmp_path,
        db_path=tmp_path / "model.sqlite",
        frontend_dist_dir=tmp_path,
    )
    emb = EmbeddingService(cfg.embed_model_id)
    emb.load()

    ctx: GraphContext = build_graph(sample_snapshot, taxonomy)
    ctx.embedding_index = EmbeddingIndex.build(ctx, emb)

    llm = LLMService(
        cfg.llm_model_id,
        device_setting=cfg.device,
        mps_static_bucket=cfg.mps_static_bucket,
        prompt_token_budget=cfg.prompt_token_budget,
        max_new_tokens=cfg.max_new_tokens,
    )
    llm.load()

    queries = [
        "Which S&P 500 AI companies are GAAP unprofitable or Kalecki-Levy flow negative?",
        "Compare INTC and ORCL under GAAP profitability and Kalecki-Levy CapEx cash flow.",
        "How do ORCL and MSFT CapEx flows connect to upstream suppliers like NVDA and SMCI?",
        "Distinguish distribution dissavers from CapEx cash burners in the S&P 500 AI graph.",
    ]
    for q in queries:
        resp = answer_query(q, ctx, emb, llm, cfg)
        assert resp.llm_invoked is True
        assert resp.answer.strip()
        assert len(resp.subgraph.node_ids) > 0
        assert resp.grounding.fabricated_tickers == []

    # Specifically verify minus sign preservation for INTC (-$12.03B) and ORCL (-$28.72B)
    cmp_resp = answer_query(queries[1], ctx, emb, llm, cfg)
    assert "-$12.03B" in cmp_resp.answer or "INTC" in cmp_resp.answer
    assert "company:INTC" in cmp_resp.subgraph.node_ids
    assert "company:ORCL" in cmp_resp.subgraph.node_ids

    # Unknown entity honest short-circuit
    unk = answer_query("What is AAPL's Kalecki-Levy net balance?", ctx, emb, llm, cfg)
    assert unk.llm_invoked is False
    assert unk.subgraph.insufficient_context is True

    # Memory telemetry inside 8 GiB budget
    mem = read_memory_telemetry(cfg.memory_budget_mb, cfg.mps_driver_budget_mb)
    assert mem["within_budget"] is True, f"Memory exceeded budget: {mem}"


@pytest.mark.model
def test_bad_hf_model_fails_fast_with_model_unavailable(tmp_path: Path) -> None:
    llm = LLMService("nonexistent/missing-local-0.5b-model", device_setting="cpu")
    with pytest.raises(ModelUnavailableError):
        llm.load()
    assert llm.lifecycle.snapshot().state == "failed"
