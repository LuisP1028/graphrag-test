"""Thread-safe shared application state holding GraphContext, models, store, and telemetry."""

from __future__ import annotations

import threading

from graphrag_kl.config import Settings
from graphrag_kl.domain.models import HealthDTO, MemoryTelemetryDTO, ModelsStatusDTO
from graphrag_kl.errors import NoSnapshotError
from graphrag_kl.graph.builder import GraphContext
from graphrag_kl.ingest.taxonomy_loader import TaxonomyBundle
from graphrag_kl.rag.embeddings import EmbeddingService
from graphrag_kl.rag.llm import LLMService
from graphrag_kl.store.sqlite_store import SqliteStore
from graphrag_kl.telemetry import read_memory_telemetry


class AppState:
    def __init__(
        self,
        *,
        settings: Settings,
        store: SqliteStore,
        taxonomy: TaxonomyBundle,
        embed_service: EmbeddingService,
        llm_service: LLMService,
        ctx: GraphContext | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self.settings = settings
        self.store = store
        self.taxonomy = taxonomy
        self.embed_service = embed_service
        self.llm_service = llm_service
        self._ctx = ctx
        self._last_query_latency_ms: float | None = None

    @property
    def ctx(self) -> GraphContext | None:
        with self._lock:
            return self._ctx

    def require_ctx(self) -> GraphContext:
        with self._lock:
            if self._ctx is None:
                raise NoSnapshotError("No active S&P 500 AI snapshot has been ingested yet.")
            return self._ctx

    def swap_ctx(self, new_ctx: GraphContext | None) -> None:
        with self._lock:
            self._ctx = new_ctx

    def record_query_latency(self, latency_ms: float) -> None:
        with self._lock:
            self._last_query_latency_ms = round(float(latency_ms), 2)

    def models_status(self) -> ModelsStatusDTO:
        mem_dict = read_memory_telemetry(
            budget_mb=self.settings.memory_budget_mb,
            mps_driver_budget_mb=self.settings.mps_driver_budget_mb,
        )
        with self._lock:
            last_lat = self._last_query_latency_ms
        return ModelsStatusDTO(
            embedding=self.embed_service.lifecycle.snapshot(),
            llm=self.llm_service.lifecycle.snapshot(),
            memory=MemoryTelemetryDTO(**mem_dict),
            last_query_latency_ms=last_lat,
        )

    def health(self) -> HealthDTO:
        models = self.models_status()
        with self._lock:
            ctx = self._ctx
        emb_state = models.embedding.state
        llm_state = models.llm.state
        degraded = emb_state == "failed" or llm_state == "failed"
        return HealthDTO(
            status="degraded" if degraded else "ok",
            snapshot_ready=ctx is not None,
            run_id=ctx.run_id if ctx else None,
            graph_version=ctx.graph_version if ctx else None,
            models=models,
        )
