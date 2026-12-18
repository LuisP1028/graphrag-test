"""CPU-pinned Hugging Face embedding singleton and cosine similarity graph index."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

import numpy as np

from graphrag_kl.errors import ModelUnavailableError
from graphrag_kl.rag.model_state import ModelLifecycle
from graphrag_kl.telemetry import get_logger, log_event

if TYPE_CHECKING:
    from graphrag_kl.graph.builder import GraphContext

logger = get_logger("graphrag_kl.embeddings")


@dataclass(frozen=True)
class SemanticHit:
    item_id: str
    kind: Literal["node", "edge"]
    score: float


class EmbeddingService:
    """Thread-safe CPU singleton for `sentence-transformers/all-MiniLM-L6-v2`."""

    def __init__(self, model_id: str = "sentence-transformers/all-MiniLM-L6-v2") -> None:
        self.model_id = model_id
        self.device = "cpu"
        self.lifecycle = ModelLifecycle("embedding", model_id, self.device)
        self._lock = threading.Lock()
        self._model = None

    def load(self) -> None:
        t0 = time.perf_counter()
        self.lifecycle.mark_loading(device=self.device)
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(self.model_id, device=self.device)
            _ = model.encode(["warmup"], normalize_embeddings=True, convert_to_numpy=True)
            with self._lock:
                self._model = model
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            self.lifecycle.mark_ready(load_ms=elapsed_ms, device=self.device)
            log_event(logger, 20, "embedding_model_ready", model_id=self.model_id, load_ms=round(elapsed_ms, 1))
        except Exception as exc:
            self.lifecycle.mark_failed(str(exc))
            log_event(logger, 40, "embedding_model_failed", model_id=self.model_id, error=str(exc))
            raise ModelUnavailableError(
                f"Failed to load embedding model {self.model_id!r}: {exc}",
                details={"model_id": self.model_id, "device": self.device},
            ) from exc

    def encode(self, texts: list[str]) -> np.ndarray:
        self.lifecycle.require_ready()
        with self._lock:
            if self._model is None:
                raise ModelUnavailableError(f"Embedding model {self.model_id!r} is not initialized.")
            vecs = self._model.encode(
                texts,
                batch_size=32,
                normalize_embeddings=True,
                convert_to_numpy=True,
                show_progress_bar=False,
            )
        return np.asarray(vecs, dtype=np.float32)


class EmbeddingIndex:
    """Normalized float32 cosine similarity matrix over sorted node and edge verbalizations."""

    def __init__(
        self,
        item_ids: list[str],
        kinds: list[Literal["node", "edge"]],
        matrix: np.ndarray,
    ) -> None:
        self.item_ids = item_ids
        self.kinds = kinds
        self.matrix = matrix

    @classmethod
    def build(cls, ctx: GraphContext, service: EmbeddingService) -> "EmbeddingIndex":
        item_ids: list[str] = []
        kinds: list[Literal["node", "edge"]] = []
        texts: list[str] = []

        for nid in sorted(ctx.node_texts):
            item_ids.append(nid)
            kinds.append("node")
            texts.append(ctx.node_texts[nid])

        for eid in sorted(ctx.edge_texts):
            item_ids.append(eid)
            kinds.append("edge")
            texts.append(ctx.edge_texts[eid])

        if not texts:
            return cls(item_ids=[], kinds=[], matrix=np.zeros((0, 384), dtype=np.float32))

        matrix = service.encode(texts)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        norms = np.where(norms > 1e-12, norms, 1.0)
        matrix = (matrix / norms).astype(np.float32)
        return cls(item_ids=item_ids, kinds=kinds, matrix=matrix)

    def search(
        self,
        query_vec: np.ndarray,
        *,
        top_k: int = 8,
        min_sim: float = 0.30,
    ) -> list[SemanticHit]:
        if len(self.item_ids) == 0:
            return []
        q = np.asarray(query_vec, dtype=np.float32).reshape(-1)
        q_norm = float(np.linalg.norm(q))
        if q_norm > 1e-12:
            q = q / q_norm
        sims = self.matrix @ q
        order = np.argsort(-sims)
        hits: list[SemanticHit] = []
        for idx in order[:top_k]:
            score = float(sims[idx])
            if score < min_sim:
                break
            hits.append(
                SemanticHit(
                    item_id=self.item_ids[int(idx)],
                    kind=self.kinds[int(idx)],
                    score=score,
                )
            )
        return hits
