"""CLI entrypoint (`models-prefetch`, `ingest`, `serve`, `graph-stats`)."""

from __future__ import annotations

import argparse
import json
import sys

import uvicorn

from graphrag_kl.api.app import create_app
from graphrag_kl.config import Settings
from graphrag_kl.graph.builder import build_graph
from graphrag_kl.graph.serialize import graph_payload
from graphrag_kl.ingest.pipeline import run_ingestion
from graphrag_kl.ingest.taxonomy_loader import load_taxonomy
from graphrag_kl.rag.llm import prefetch_models
from graphrag_kl.store.sqlite_store import SqliteStore


def _cmd_models_prefetch(cfg: Settings) -> int:
    prefetch_models(cfg.embed_model_id, cfg.llm_model_id)
    print(json.dumps({"status": "ok", "embed_model_id": cfg.embed_model_id, "llm_model_id": cfg.llm_model_id}))
    return 0


def _cmd_ingest(cfg: Settings) -> int:
    store = SqliteStore(cfg.db_path)
    taxonomy = load_taxonomy()
    try:
        res = run_ingestion(store, taxonomy)
        print(res.model_dump_json(indent=2))
        return 0
    finally:
        store.close()


def _cmd_graph_stats(cfg: Settings) -> int:
    store = SqliteStore(cfg.db_path)
    taxonomy = load_taxonomy()
    try:
        store.open()
        snapshot = store.load_active_snapshot()
        if snapshot is None:
            print(json.dumps({"status": "empty"}))
            return 1
        ctx = build_graph(snapshot, taxonomy)
        payload = graph_payload(ctx)
        print(
            json.dumps(
                {
                    "status": "ok",
                    "run_id": payload.run_id,
                    "graph_version": payload.graph_version,
                    "sp500_count": payload.sp500_count,
                    "node_count": len(payload.nodes),
                    "edge_count": len(payload.edges),
                    "counts": payload.counts.model_dump(),
                },
                indent=2,
            )
        )
        return 0
    finally:
        store.close()


def _cmd_serve(cfg: Settings) -> int:
    app = create_app(cfg)
    uvicorn.run(app, host=cfg.host, port=cfg.port, log_level="info")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="graphrag_kl")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("models-prefetch", help="Download/verify local HF models")
    sub.add_parser("ingest", help="Run live Wikipedia + yfinance ingestion")
    sub.add_parser("graph-stats", help="Print active persisted graph counts")

    serve_p = sub.add_parser("serve", help="Run FastAPI backend server")
    serve_p.add_argument("--host", default=None)
    serve_p.add_argument("--port", type=int, default=None)
    serve_p.add_argument("--frontend", action="store_true")

    args = parser.parse_args(argv)
    serve_frontend = bool(getattr(args, "frontend", False))
    cfg = Settings.from_env(serve_frontend=serve_frontend)

    if args.command == "serve":
        overrides = {}
        if args.host is not None:
            overrides["host"] = args.host
        if args.port is not None:
            overrides["port"] = args.port
        if overrides:
            cfg = Settings(
                **{
                    **cfg.__dict__,
                    **overrides,
                }
            )
        return _cmd_serve(cfg)
    if args.command == "models-prefetch":
        return _cmd_models_prefetch(cfg)
    if args.command == "ingest":
        return _cmd_ingest(cfg)
    if args.command == "graph-stats":
        return _cmd_graph_stats(cfg)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
