"""Live external network ingestion verification (@pytest.mark.live)."""

from __future__ import annotations

from pathlib import Path

import pytest

from graphrag_kl.graph.builder import build_graph
from graphrag_kl.graph.serialize import graph_payload
from graphrag_kl.ingest.pipeline import run_ingestion
from graphrag_kl.ingest.taxonomy_loader import load_taxonomy
from graphrag_kl.store.sqlite_store import SqliteStore


@pytest.mark.live
def test_live_wikipedia_and_yfinance_ingestion(tmp_path: Path) -> None:
    store = SqliteStore(tmp_path / "live.sqlite")
    taxonomy = load_taxonomy()
    try:
        res = run_ingestion(store, taxonomy)
        assert res.sp500_count >= 490
        assert res.fetched_count >= 38

        snap = store.load_active_snapshot()
        assert snap is not None
        ctx = build_graph(snap, taxonomy)
        payload = graph_payload(ctx)
        assert payload.counts.total_companies >= 38
        assert (
            payload.counts.gaap_unprofitable > 0 or payload.counts.kl_flow_negative > 0
        ), "Expected non-empty unprofitable S&P 500 AI companies under GAAP or KL lenses."
    finally:
        store.close()
