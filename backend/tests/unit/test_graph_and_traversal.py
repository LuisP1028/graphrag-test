"""Unit tests for knowledge graph construction, serialization, and path-aware k-hop traversal."""

from __future__ import annotations

import pytest

from graphrag_kl.errors import UnknownNodeError
from graphrag_kl.graph.builder import GraphContext
from graphrag_kl.graph.serialize import graph_payload, node_detail
from graphrag_kl.graph.traversal import expand_subgraph


def test_graph_payload_and_node_detail(sample_graph: GraphContext) -> None:
    payload = graph_payload(sample_graph)
    assert payload.counts.total_companies == 8
    assert payload.counts.gaap_unprofitable == 2  # INTC, CRWD
    assert payload.counts.kl_cash_burner == 2  # ORCL, SMCI
    assert payload.counts.kl_distribution_dissaver == 2  # MSFT, CRM
    assert payload.counts.kl_flow_negative == 4

    detail = node_detail(sample_graph, "company:ORCL")
    assert detail.snapshot is not None
    assert detail.snapshot.ticker == "ORCL"
    assert any(nb.node_id == "company:NVDA" for nb in detail.neighbors)

    with pytest.raises(UnknownNodeError):
        node_detail(sample_graph, "company:UNKNOWN")


def test_expand_subgraph_preserves_explicit_anchors_and_supply_paths(sample_graph: GraphContext) -> None:
    sub = expand_subgraph(
        sample_graph.graph,
        ["company:ORCL", "company:MSFT", "company:NVDA", "company:SMCI"],
        explicit_anchors={"company:ORCL", "company:MSFT", "company:NVDA", "company:SMCI"},
        k=2,
        max_nodes=25,
        max_edges=60,
    )
    assert sub.node_ids[:4] == ["company:ORCL", "company:MSFT", "company:NVDA", "company:SMCI"]
    assert "e:SUPPLIES_OR_DEPENDS_ON:NVDA->ORCL" in sub.edge_ids
    assert "e:SUPPLIES_OR_DEPENDS_ON:SMCI->ORCL" in sub.edge_ids
