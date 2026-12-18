#!/usr/bin/env python3
"""Export the live persisted Kalecki-Levy Knowledge Graph snapshot for GitHub Pages static hosting."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from graphrag_kl.config import Settings
from graphrag_kl.domain.kalecki_levy import get_methodology
from graphrag_kl.graph.builder import build_graph
from graphrag_kl.graph.serialize import graph_payload, node_detail
from graphrag_kl.ingest.pipeline import run_ingestion
from graphrag_kl.ingest.taxonomy_loader import load_taxonomy
from graphrag_kl.store.sqlite_store import SqliteStore


def main() -> int:
    cfg = Settings.from_env(serve_frontend=False)
    out_dir = ROOT / "frontend" / "public" / "static-data"
    out_dir.mkdir(parents=True, exist_ok=True)

    store = SqliteStore(cfg.db_path)
    taxonomy = load_taxonomy()
    try:
        store.open()
        snapshot = store.load_active_snapshot()
        if snapshot is None:
            print("No local SQLite snapshot found; running live Wikipedia + yfinance ingestion...")
            run_ingestion(store, taxonomy)
            snapshot = store.load_active_snapshot()
        if snapshot is None:
            raise RuntimeError("Ingestion completed but no active snapshot could be loaded.")

        ctx = build_graph(snapshot, taxonomy)
        payload = graph_payload(ctx)
        methodology = get_methodology()
        nodes_map = {n.id: node_detail(ctx, n.id).model_dump(mode="json") for n in payload.nodes}

        (out_dir / "graph.json").write_text(
            json.dumps(payload.model_dump(mode="json"), separators=(",", ":")),
            encoding="utf-8",
        )
        (out_dir / "methodology.json").write_text(
            json.dumps(methodology.model_dump(mode="json"), separators=(",", ":")),
            encoding="utf-8",
        )
        (out_dir / "nodes.json").write_text(
            json.dumps(nodes_map, separators=(",", ":")),
            encoding="utf-8",
        )

        print(
            json.dumps(
                {
                    "status": "ok",
                    "out_dir": str(out_dir),
                    "run_id": payload.run_id,
                    "graph_version": payload.graph_version,
                    "sp500_count": payload.sp500_count,
                    "nodes": len(payload.nodes),
                    "edges": len(payload.edges),
                    "counts": payload.counts.model_dump(),
                },
                indent=2,
            )
        )
        return 0
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
