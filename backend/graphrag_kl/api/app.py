"""FastAPI app factory with lifespan warmup, fail-fast error envelopes, and static SPA fallback."""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from graphrag_kl.api.jobs import RefreshJobRunner
from graphrag_kl.api.routes import router as api_router
from graphrag_kl.api.state import AppState
from graphrag_kl.config import Settings
from graphrag_kl.errors import GraphRAGError
from graphrag_kl.graph.builder import build_graph
from graphrag_kl.ingest.taxonomy_loader import TaxonomyBundle, load_taxonomy
from graphrag_kl.rag.embeddings import EmbeddingIndex, EmbeddingService
from graphrag_kl.rag.llm import LLMService
from graphrag_kl.store.sqlite_store import SqliteStore
from graphrag_kl.telemetry import get_logger, log_event

logger = get_logger("graphrag_kl.api")


def create_app(
    settings: Settings | None = None,
    *,
    embed_service: EmbeddingService | None = None,
    llm_service: LLMService | None = None,
    store: SqliteStore | None = None,
    taxonomy: TaxonomyBundle | None = None,
) -> FastAPI:
    cfg = settings or Settings.from_env()
    tax = taxonomy or load_taxonomy()
    db_store = store or SqliteStore(cfg.db_path)
    emb = embed_service or EmbeddingService(cfg.embed_model_id)
    llm = llm_service or LLMService(
        cfg.llm_model_id,
        device_setting=cfg.device,
        mps_static_bucket=cfg.mps_static_bucket,
        prompt_token_budget=cfg.prompt_token_budget,
        max_new_tokens=cfg.max_new_tokens,
        lock_timeout_s=cfg.llm_lock_timeout_s,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db_store.open()
        snapshot = db_store.load_active_snapshot()
        initial_ctx = build_graph(snapshot, tax) if snapshot is not None else None
        app_state = AppState(
            settings=cfg,
            store=db_store,
            taxonomy=tax,
            embed_service=emb,
            llm_service=llm,
            ctx=initial_ctx,
        )
        refresh_runner = RefreshJobRunner(app_state)
        app.state.app_state = app_state
        app.state.refresh_runner = refresh_runner

        warmup_stop = threading.Event()
        warmup_thread: threading.Thread | None = None

        def _warmup() -> None:
            try:
                emb.load()
                if warmup_stop.is_set():
                    return
                cur_ctx = app_state.ctx
                if cur_ctx is not None:
                    cur_ctx.embedding_index = EmbeddingIndex.build(cur_ctx, emb)
            except Exception as exc:
                log_event(logger, 40, "warmup_embedding_failed", error=str(exc))

            if warmup_stop.is_set():
                return
            try:
                llm.load()
            except Exception as exc:
                log_event(logger, 40, "warmup_llm_failed", error=str(exc))

        if not cfg.skip_model_warmup:
            warmup_thread = threading.Thread(target=_warmup, name="hf-warmup", daemon=True)
            warmup_thread.start()

        try:
            yield
        finally:
            warmup_stop.set()
            refresh_runner.cancel_and_wait(timeout_s=5.0)
            if warmup_thread is not None and warmup_thread.is_alive():
                warmup_thread.join(timeout=2.0)
            db_store.close()

    app = FastAPI(
        title="S&P 500 AI Kalecki-Levy GraphRAG",
        version="0.3.0",
        lifespan=lifespan,
    )
    app.include_router(api_router)

    @app.exception_handler(GraphRAGError)
    async def _handle_graphrag_error(_req: Request, exc: GraphRAGError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.to_envelope())

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(_req: Request, exc: RequestValidationError) -> JSONResponse:
        errors = jsonable_encoder(exc.errors())
        first_msg = errors[0].get("msg", "Invalid request payload.") if errors else "Invalid request."
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_query",
                    "message": first_msg,
                    "hint": "Provide a non-empty question between 1 and 500 characters.",
                    "details": {"errors": errors},
                    "diagnostic_id": uuid4().hex[:12],
                }
            },
        )

    @app.exception_handler(HTTPException)
    async def _handle_http_exc(_req: Request, exc: HTTPException) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": "http_error",
                    "message": str(exc.detail),
                    "hint": "Check the API endpoint path and request parameters.",
                    "details": {},
                    "diagnostic_id": uuid4().hex[:12],
                }
            },
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(_req: Request, exc: Exception) -> JSONResponse:
        diag_id = uuid4().hex[:12]
        log_event(logger, 40, "unhandled_api_error", diagnostic_id=diag_id, error=str(exc))
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": f"Unexpected server error: {type(exc).__name__}",
                    "hint": "Inspect server logs using diagnostic_id.",
                    "details": {},
                    "diagnostic_id": diag_id,
                }
            },
        )

    @app.api_route("/api/{rest_path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
    async def _api_not_found(rest_path: str) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content={
                "error": {
                    "code": "not_found",
                    "message": f"Unknown API endpoint: /api/{rest_path}",
                    "hint": "Check /api/health, /api/graph, /api/methodology, or /api/query.",
                    "details": {},
                    "diagnostic_id": uuid4().hex[:12],
                }
            },
        )

    dist_dir = cfg.frontend_dist_dir
    if cfg.serve_frontend and dist_dir.exists():
        assets_dir = dist_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        index_html = dist_dir / "index.html"

        @app.get("/{full_path:path}")
        async def _spa_fallback(full_path: str):
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and str(candidate).startswith(str(dist_dir.resolve())):
                return FileResponse(str(candidate))
            return FileResponse(str(index_html))

    return app
