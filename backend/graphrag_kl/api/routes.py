"""FastAPI REST endpoints for health, graph, methodology, GraphRAG query, and live refresh."""

from __future__ import annotations

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool

from graphrag_kl.api.jobs import RefreshJobRunner
from graphrag_kl.api.state import AppState
from graphrag_kl.domain.kalecki_levy import get_methodology
from graphrag_kl.domain.models import (
    GraphPayload,
    HealthDTO,
    MethodologyDTO,
    ModelsStatusDTO,
    NodeDetail,
    QueryRequest,
    QueryResponse,
    RefreshJobDTO,
)
from graphrag_kl.errors import UnknownNodeError
from graphrag_kl.graph.serialize import graph_payload, node_detail
from graphrag_kl.rag.pipeline import answer_query

router = APIRouter(prefix="/api")


def _state(request: Request) -> AppState:
    return request.app.state.app_state


def _runner(request: Request) -> RefreshJobRunner:
    return request.app.state.refresh_runner


@router.get("/health", response_model=HealthDTO)
def api_health(request: Request) -> HealthDTO:
    return _state(request).health()


@router.get("/models/status", response_model=ModelsStatusDTO)
def api_models_status(request: Request) -> ModelsStatusDTO:
    return _state(request).models_status()


@router.get("/methodology", response_model=MethodologyDTO)
def api_methodology() -> MethodologyDTO:
    return get_methodology()


@router.get("/graph", response_model=GraphPayload)
def api_graph(request: Request) -> GraphPayload:
    ctx = _state(request).require_ctx()
    return graph_payload(ctx)


@router.get("/nodes/{node_id:path}", response_model=NodeDetail)
def api_node_detail(node_id: str, request: Request) -> NodeDetail:
    ctx = _state(request).require_ctx()
    return node_detail(ctx, node_id)


@router.post("/query", response_model=QueryResponse)
async def api_query(body: QueryRequest, request: Request) -> QueryResponse:
    app_state = _state(request)
    ctx = app_state.require_ctx()
    response = await run_in_threadpool(
        answer_query,
        body.question,
        ctx,
        app_state.embed_service,
        app_state.llm_service,
        app_state.settings,
    )
    app_state.record_query_latency(response.timings.total_ms)
    return response


@router.post("/refresh", status_code=202)
def api_refresh_start(request: Request) -> dict[str, str]:
    job = _runner(request).start()
    return {"job_id": job.job_id}


@router.get("/refresh/{job_id}", response_model=RefreshJobDTO)
def api_refresh_status(job_id: str, request: Request) -> RefreshJobDTO:
    job = _runner(request).get_job(job_id)
    if job is None:
        raise UnknownNodeError(f"Unknown refresh job {job_id!r}.")
    return job
