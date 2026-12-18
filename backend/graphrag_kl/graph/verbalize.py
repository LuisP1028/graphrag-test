"""Deterministic node and edge verbalizations for embeddings and node inspector."""

from __future__ import annotations

from typing import Any

import networkx as nx

from graphrag_kl.domain.formatting import format_pct, format_usd


def verbalize_node(node_id: str, data: dict[str, Any]) -> str:
    """Create a concise, accurate text description of a graph node for embedding search."""
    ntype = data.get("node_type", "")
    label = data.get("label", node_id)
    if ntype == "Company":
        ticker = data.get("ticker", "")
        role = data.get("primary_role", "")
        sector = data.get("gics_sector", "")
        ni = format_usd(data.get("net_income"))
        oi = format_usd(data.get("operating_income"))
        capex = format_usd(data.get("capex"))
        fcf = format_usd(data.get("fcf_computed"))
        kl_bal = format_usd(data.get("kl_net_balance"))
        margin = format_pct(data.get("operating_margin"))
        regimes = ", ".join(data.get("regimes", []))
        rationale = data.get("ai_rationale", "")
        return (
            f"{label} ({ticker}) is an S&P 500 AI company in {role} ({sector}). "
            f"Regimes: {regimes}. Net Income {ni}, Operating Income {oi} (margin {margin}), "
            f"CapEx {capex}, Free Cash Flow {fcf}, Kalecki-Levy Net Balance {kl_bal}. {rationale}"
        )
    desc = data.get("description", "")
    return f"{ntype} {label}: {desc}".strip()


def verbalize_edge(
    src: str,
    dst: str,
    eid: str,
    data: dict[str, Any],
    graph: nx.MultiDiGraph,
) -> str:
    """Create a concise directional edge verbalization without cross-contaminating dollar values."""
    src_data = graph.nodes[src]
    dst_data = graph.nodes[dst]
    src_label = src_data.get("label", src)
    dst_label = dst_data.get("label", dst)
    src_ticker = src_data.get("ticker")
    dst_ticker = dst_data.get("ticker")
    src_disp = f"{src_label} ({src_ticker})" if src_ticker else src_label
    dst_disp = f"{dst_label} ({dst_ticker})" if dst_ticker else dst_label

    etype = data.get("edge_type", eid)
    rationale = data.get("rationale") or ""
    if etype == "SUPPLIES_OR_DEPENDS_ON":
        return f"{src_disp} supplies AI infrastructure to {dst_disp} ({etype}). {rationale}".strip()
    if etype == "AI_ECOSYSTEM_LINK":
        rel = data.get("relation", "ecosystem")
        return f"{src_disp} has {rel} ecosystem link with {dst_disp} ({etype}). {rationale}".strip()
    if etype == "DRIVES_KL_TERM":
        weight = format_usd(data.get("weight"))
        mapping = data.get("mapping", "direct")
        return f"{src_disp} drives {dst_disp} via {weight} ({mapping} mapping)."
    return f"{src_disp} --[{etype}]--> {dst_disp}."
