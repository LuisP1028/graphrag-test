"""Single-flight background RefreshJobRunner with progress tracking and atomic GraphContext swap."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from uuid import uuid4

from graphrag_kl.api.state import AppState
from graphrag_kl.domain.models import RefreshJobDTO
from graphrag_kl.errors import RefreshInProgressError
from graphrag_kl.graph.builder import build_graph
from graphrag_kl.ingest.pipeline import run_ingestion
from graphrag_kl.rag.embeddings import EmbeddingIndex
from graphrag_kl.telemetry import get_logger, log_event

logger = get_logger("graphrag_kl.jobs")


class RefreshJobRunner:
    def __init__(self, app_state: AppState) -> None:
        self._state = app_state
        self._lock = threading.RLock()
        self._jobs: dict[str, RefreshJobDTO] = {}
        self._active_job_id: str | None = None
        self._active_thread: threading.Thread | None = None
        self._cancel_event = threading.Event()

    def start(self) -> RefreshJobDTO:
        with self._lock:
            if self._active_job_id is not None:
                active = self._jobs.get(self._active_job_id)
                if active and active.status in {"queued", "running"}:
                    raise RefreshInProgressError(
                        f"Refresh job {self._active_job_id} is already {active.status}.",
                        details={"job_id": self._active_job_id},
                    )
            job_id = f"job-{uuid4().hex[:10]}"
            self._cancel_event.clear()
            job = RefreshJobDTO(
                job_id=job_id,
                status="queued",
                started_at=datetime.now(timezone.utc).isoformat(),
                progress_completed=0,
                progress_total=len(self._state.taxonomy.companies),
                current_ticker=None,
            )
            self._jobs[job_id] = job
            self._active_job_id = job_id
            thread = threading.Thread(
                target=self._run_job,
                args=(job_id,),
                name=f"refresh-{job_id}",
                daemon=True,
            )
            self._active_thread = thread
            thread.start()
            return job

    def get_job(self, job_id: str) -> RefreshJobDTO | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _update_job(self, job_id: str, **updates: object) -> None:
        with self._lock:
            cur = self._jobs.get(job_id)
            if cur is not None:
                self._jobs[job_id] = cur.model_copy(update=updates)

    def _run_job(self, job_id: str) -> None:
        self._update_job(job_id, status="running")
        try:
            def _progress(completed: int, total: int, ticker: str | None) -> None:
                self._update_job(
                    job_id,
                    progress_completed=completed,
                    progress_total=total,
                    current_ticker=ticker,
                )

            result = run_ingestion(
                self._state.store,
                self._state.taxonomy,
                cancel_event=self._cancel_event,
                progress_cb=_progress,
            )
            snapshot = self._state.store.load_active_snapshot()
            if snapshot is not None:
                new_ctx = build_graph(snapshot, self._state.taxonomy)
                if self._state.embed_service.lifecycle.snapshot().state == "ready":
                    new_ctx.embedding_index = EmbeddingIndex.build(new_ctx, self._state.embed_service)
                self._state.swap_ctx(new_ctx)

            self._update_job(
                job_id,
                status="completed",
                finished_at=datetime.now(timezone.utc).isoformat(),
                current_ticker=None,
                run_id=result.run_id,
            )
        except Exception as exc:
            status = "cancelled" if self._cancel_event.is_set() else "failed"
            self._update_job(
                job_id,
                status=status,
                finished_at=datetime.now(timezone.utc).isoformat(),
                current_ticker=None,
                error=str(exc),
            )
            log_event(logger, 40, "refresh_job_failed", job_id=job_id, status=status, error=str(exc))
        finally:
            with self._lock:
                if self._active_job_id == job_id:
                    self._active_job_id = None

    def cancel_and_wait(self, timeout_s: float = 5.0) -> None:
        self._cancel_event.set()
        with self._lock:
            th = self._active_thread
        if th is not None and th.is_alive():
            th.join(timeout=timeout_s)
