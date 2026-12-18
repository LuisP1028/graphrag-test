"""Graph serialization into GraphPayload and NodeDetail REST DTOs."""

from __future__ import annotations

from graphrag_kl.domain.models import (
    CohortCounts,
    GraphEdgeDTO,
    GraphNodeDTO,
    GraphPayload,
    NeighborLinkDTO,
    NodeDetail,
)
from graphrag_kl.errors import UnknownNodeError
from graphrag_kl.graph.builder import GraphContext


def _node_dto(ctx: GraphContext, nid: str) -> GraphNodeDTO:
    d = ctx.graph.nodes[nid]
    return GraphNodeDTO(
        id=nid,
        node_type=d["node_type"],
        label=d["label"],
        ticker=d.get("ticker"),
        primary_role=d.get("primary_role"),
        gics_sector=d.get("gics_sector"),
        primary_regime=d.get("primary_regime"),
        regimes=list(d.get("regimes", [])),
        gaap_unprofitable=d.get("gaap_unprofitable"),
        kl_flow_negative=d.get("kl_flow_negative"),
        kl_cash_burner=d.get("kl_cash_burner"),
        kl_distribution_dissaver=d.get("kl_distribution_dissaver"),
        profitable_net_saver=d.get("profitable_net_saver"),
        net_income=d.get("net_income"),
        operating_income=d.get("operating_income"),
        capex=d.get("capex"),
        fcf_computed=d.get("fcf_computed"),
        distributions=d.get("distributions"),
        kl_net_balance=d.get("kl_net_balance"),
        fiscal_period_end=d.get("fiscal_period_end"),
        data_source=d.get("data_source"),
        is_stale=bool(d.get("is_stale", False)),
        description=str(d.get("description", "")),
    )


def graph_payload(ctx: GraphContext) -> GraphPayload:
    """Serialize full Knowledge Graph into REST GraphPayload DTO."""
    companies = list(ctx.companies.values())
    gaap_cnt = sum(1 for c in companies if c.classification.gaap_unprofitable is True)
    kl_cnt = sum(1 for c in companies if c.classification.kl_flow_negative is True)
    burner_cnt = sum(1 for c in companies if c.classification.kl_cash_burner is True)
    dissaver_cnt = sum(1 for c in companies if c.classification.kl_distribution_dissaver is True)
    dual_cnt = sum(
        1
        for c in companies
        if c.classification.gaap_unprofitable is True and c.classification.kl_flow_negative is True
    )
    saver_cnt = sum(1 for c in companies if c.classification.profitable_net_saver is True)
    indet_cnt = sum(1 for c in companies if "indeterminate" in c.classification.regimes)

    counts = CohortCounts(
        total_companies=len(companies),
        gaap_unprofitable=gaap_cnt,
        kl_flow_negative=kl_cnt,
        kl_cash_burner=burner_cnt,
        kl_distribution_dissaver=dissaver_cnt,
        dual_unprofitable=dual_cnt,
        profitable_net_saver=saver_cnt,
        indeterminate=indet_cnt,
    )

    nodes = [_node_dto(ctx, nid) for nid in sorted(ctx.graph.nodes)]
    edges: list[GraphEdgeDTO] = []
    for src, dst, key, data in sorted(ctx.graph.edges(keys=True, data=True), key=lambda x: str(x[2])):
        edges.append(
            GraphEdgeDTO(
                id=str(data.get("id", key)),
                source=src,
                target=dst,
                edge_type=data["edge_type"],
                weight=data.get("weight"),
                label=str(data.get("label", "")),
                rationale=data.get("rationale"),
                source_url=data.get("source_url"),
                relation=data.get("relation"),
                mapping=data.get("mapping"),
            )
        )

    roles = [ctx.taxonomy.roles[rid] for rid in sorted(ctx.taxonomy.roles)]
    return GraphPayload(
        run_id=ctx.run_id,
        graph_version=ctx.graph_version,
        fetched_at=ctx.fetched_at,
        sp500_count=ctx.sp500_count,
        counts=counts,
        roles=roles,
        nodes=nodes,
        edges=edges,
    )


def node_detail(ctx: GraphContext, node_id: str) -> NodeDetail:
    """Serialize selected node, optional CompanySnapshot, and sorted neighbors."""
    if node_id not in ctx.graph:
        raise UnknownNodeError(f"Node {node_id!r} does not exist in active graph.")

    node_dto = _node_dto(ctx, node_id)
    snapshot = ctx.companies.get(node_dto.ticker) if node_dto.ticker else None

    neighbors: list[NeighborLinkDTO] = []
    for _src, dst, key, data in ctx.graph.out_edges(node_id, keys=True, data=True):
        dst_data = ctx.graph.nodes[dst]
        neighbors.append(
            NeighborLinkDTO(
                edge_id=str(data.get("id", key)),
                edge_type=data["edge_type"],
                direction="outgoing",
                node_id=dst,
                node_label=dst_data["label"],
                node_type=dst_data["node_type"],
                weight=data.get("weight"),
                rationale=data.get("rationale"),
                source_url=data.get("source_url"),
            )
        )
    for src, _dst, key, data in ctx.graph.in_edges(node_id, keys=True, data=True):
        src_data = ctx.graph.nodes[src]
        neighbors.append(
            NeighborLinkDTO(
                edge_id=str(data.get("id", key)),
                edge_type=data["edge_type"],
                direction="incoming",
                node_id=src,
                node_label=src_data["label"],
                node_type=src_data["node_type"],
                weight=data.get("weight"),
                rationale=data.get("rationale"),
                source_url=data.get("source_url"),
            )
        )

    neighbors.sort(key=lambda n: (n.direction, n.edge_type, n.node_label))
    return NodeDetail(
        node=node_dto,
        snapshot=snapshot,
        neighbors=neighbors,
        verbalization=ctx.node_texts.get(node_id, ""),
    )
