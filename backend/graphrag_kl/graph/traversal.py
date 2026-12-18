"""Anchor-guaranteed, path-aware, hub-bounded k-hop subgraph expansion."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

import networkx as nx

HUB_TYPES: frozenset[str] = frozenset(
    {"AIRole", "Sector", "ProfitabilityRegime", "KaleckiLevyTerm"}
)

_EDGE_PRIORITY: dict[str, int] = {
    "SUPPLIES_OR_DEPENDS_ON": 0,
    "AI_ECOSYSTEM_LINK": 1,
    "CLASSIFIED_AS": 2,
    "HAS_AI_ROLE": 3,
    "DRIVES_KL_TERM": 4,
    "OPERATES_IN_SECTOR": 5,
}


@dataclass(frozen=True)
class SubgraphResult:
    node_ids: list[str]
    edge_ids: list[str]
    explicit_anchors: list[str]
    semantic_anchors: list[str]


def _company_priority_score(g: nx.MultiDiGraph, nid: str, relevance: dict[str, float]) -> tuple[float, float]:
    data = g.nodes[nid]
    rel = relevance.get(nid, 0.0)
    regime_boost = 0.25 if (data.get("gaap_unprofitable") or data.get("kl_flow_negative")) else 0.0
    capex = float(data.get("capex") or 0.0) / 1e12
    return (rel + regime_boost, capex)


def _incident_edges_sorted(
    g: nx.MultiDiGraph,
    nid: str,
    relevance: dict[str, float],
) -> list[tuple[int, str, str, str, dict]]:
    """Return incident edges sorted by semantic edge priority then neighbor score."""
    items: list[tuple[int, tuple[float, float], str, str, str, dict]] = []
    for src, dst, _key, data in g.out_edges(nid, keys=True, data=True):
        etype = str(data.get("edge_type", ""))
        prio = _EDGE_PRIORITY.get(etype, 9)
        nb = dst
        score = _company_priority_score(g, nb, relevance)
        items.append((prio, (-score[0], -score[1]), str(data.get("id", "")), src, dst, dict(data)))  # type: ignore[arg-type]
    for src, dst, _key, data in g.in_edges(nid, keys=True, data=True):
        etype = str(data.get("edge_type", ""))
        prio = _EDGE_PRIORITY.get(etype, 9)
        nb = src
        score = _company_priority_score(g, nb, relevance)
        items.append((prio, (-score[0], -score[1]), str(data.get("id", "")), src, dst, dict(data)))  # type: ignore[arg-type]
    items.sort(key=lambda x: (x[0], x[1], x[2]))
    return [(p, eid, s, d, dt) for p, _sc, eid, s, d, dt in items]


def expand_subgraph(
    g: nx.MultiDiGraph,
    anchors: list[str],
    *,
    explicit_anchors: set[str] | None = None,
    k: int = 2,
    relevance: dict[str, float] | None = None,
    max_nodes: int = 40,
    max_edges: int = 90,
    hub_fanout: int = 12,
) -> SubgraphResult:
    """Expand a bounded k-hop subgraph preserving explicit anchors and <=2-hop supply paths."""
    rel = relevance or {}
    exp_set = {a for a in (explicit_anchors or set()) if a in g}
    ordered_explicit = [a for a in anchors if a in exp_set]
    for a in sorted(exp_set):
        if a not in ordered_explicit:
            ordered_explicit.append(a)
    ordered_semantic = [a for a in anchors if a in g and a not in exp_set]

    selected_nodes: list[str] = []
    seen_nodes: set[str] = set()
    hop_map: dict[str, int] = {}

    def _add_node(nid: str, hop: int) -> bool:
        if nid not in g:
            return False
        if nid in seen_nodes:
            return True
        if len(selected_nodes) >= max_nodes:
            return False
        seen_nodes.add(nid)
        selected_nodes.append(nid)
        hop_map[nid] = hop
        return True

    # 1. Guarantee explicit anchors enter at hop 0 first
    for nid in ordered_explicit:
        _add_node(nid, 0)
    for nid in ordered_semantic:
        _add_node(nid, 0)

    # 2. Path-preserving <= 2-hop Company supply/ecosystem paths between explicit anchors
    comp_explicit = [n for n in ordered_explicit if g.nodes[n].get("node_type") == "Company"]
    if len(comp_explicit) >= 2:
        supply_undirected = nx.Graph()
        for src, dst, _key, data in g.edges(keys=True, data=True):
            if data.get("edge_type") in {"SUPPLIES_OR_DEPENDS_ON", "AI_ECOSYSTEM_LINK"}:
                supply_undirected.add_edge(src, dst)
        for i in range(len(comp_explicit)):
            for j in range(i + 1, len(comp_explicit)):
                u, v = comp_explicit[i], comp_explicit[j]
                if u in supply_undirected and v in supply_undirected:
                    try:
                        for path in nx.all_simple_paths(supply_undirected, u, v, cutoff=2):
                            for step_nid in path:
                                _add_node(step_nid, 1 if step_nid not in exp_set else 0)
                    except nx.NetworkXNoPath:
                        pass

    # 3. Hub-bounded BFS out to depth k
    queue: deque[tuple[str, int]] = deque()
    for nid in list(selected_nodes):
        ntype = g.nodes[nid].get("node_type")
        if hop_map[nid] == 0 or ntype not in HUB_TYPES:
            queue.append((nid, hop_map[nid]))

    while queue and len(selected_nodes) < max_nodes:
        cur, depth = queue.popleft()
        if depth >= k:
            continue
        cur_is_hub = g.nodes[cur].get("node_type") in HUB_TYPES
        if cur_is_hub and depth > 0:
            # Terminal leaf when reached via hop > 0
            continue

        incident = _incident_edges_sorted(g, cur, rel)
        added_from_hub = 0
        for _prio, _eid, src, dst, _dt in incident:
            if len(selected_nodes) >= max_nodes:
                break
            nb = dst if src == cur else src
            if cur_is_hub and added_from_hub >= hub_fanout:
                break
            if nb not in seen_nodes:
                if _add_node(nb, depth + 1):
                    if cur_is_hub:
                        added_from_hub += 1
                    nb_is_hub = g.nodes[nb].get("node_type") in HUB_TYPES
                    if not nb_is_hub and (depth + 1) < k:
                        queue.append((nb, depth + 1))

    # 4. Collect connecting edges between selected nodes, prioritizing supply/ecosystem & explicit anchors
    edge_candidates: list[tuple[int, int, str]] = []
    for src, dst, _key, data in g.edges(keys=True, data=True):
        if src in seen_nodes and dst in seen_nodes:
            eid = str(data.get("id", ""))
            etype = str(data.get("edge_type", ""))
            prio = _EDGE_PRIORITY.get(etype, 9)
            touches_explicit = 0 if (src in exp_set or dst in exp_set) else 1
            edge_candidates.append((prio, touches_explicit, eid))

    edge_candidates.sort()
    selected_edges: list[str] = []
    seen_edges: set[str] = set()
    for _prio, _exp, eid in edge_candidates:
        if eid and eid not in seen_edges:
            seen_edges.add(eid)
            selected_edges.append(eid)
            if len(selected_edges) >= max_edges:
                break

    return SubgraphResult(
        node_ids=selected_nodes,
        edge_ids=selected_edges,
        explicit_anchors=ordered_explicit,
        semantic_anchors=ordered_semantic,
    )
