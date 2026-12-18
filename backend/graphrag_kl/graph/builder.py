"""Build NetworkX MultiDiGraph and deterministic SHA-256 graph_version from ActiveSnapshot."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import networkx as nx

from graphrag_kl.domain.kalecki_levy import TERMS
from graphrag_kl.domain.models import ActiveSnapshot, CompanySnapshot, SP500Constituent
from graphrag_kl.graph.verbalize import verbalize_edge, verbalize_node
from graphrag_kl.ingest.taxonomy_loader import TaxonomyBundle

if TYPE_CHECKING:
    from graphrag_kl.rag.embeddings import EmbeddingIndex

_REGIME_METADATA: dict[str, tuple[str, str]] = {
    "gaap_unprofitable": (
        "GAAP Unprofitable",
        "Companies with TTM GAAP Net Income < 0 or Operating Income < 0.",
    ),
    "kl_flow_negative": (
        "Kalecki-Levy Flow Negative",
        "Net corporate dissavers with FCF < 0 (Cash Burner) or KL_Net_Balance < 0 (Distribution Dissaver).",
    ),
    "profitable_net_saver": (
        "Profitable Net Saver",
        "Self-funding AI peers with GAAP profitability and non-negative FCF & KL_Net_Balance.",
    ),
    "indeterminate": (
        "Indeterminate",
        "Companies missing one or more required GAAP or cash-flow inputs (3-valued Kleene indeterminate).",
    ),
}


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


@dataclass
class GraphContext:
    graph: nx.MultiDiGraph
    run_id: str
    graph_version: str
    fetched_at: str
    sp500_count: int
    companies: dict[str, CompanySnapshot]
    constituents_by_ticker: dict[str, SP500Constituent]
    taxonomy: TaxonomyBundle
    node_texts: dict[str, str]
    edge_texts: dict[str, str]
    edge_lookup: dict[str, tuple[str, str, str]]
    embedding_index: EmbeddingIndex | None = field(default=None)


def build_graph(snapshot: ActiveSnapshot, taxonomy: TaxonomyBundle) -> GraphContext:
    """Construct the typed property MultiDiGraph from an ActiveSnapshot and TaxonomyBundle."""
    g = nx.MultiDiGraph()
    companies_map = {c.ticker: c for c in snapshot.companies}
    constituents_map = {c.ticker: c for c in snapshot.constituents}

    # 1. Add KaleckiLevyTerm nodes
    for term in TERMS:
        nid = f"klterm:{term['id']}"
        g.add_node(
            nid,
            id=nid,
            node_type="KaleckiLevyTerm",
            label=f"{term['symbol']} · {term['name']}",
            description=term["description"],
        )

    # 2. Add ProfitabilityRegime nodes (always include the 3 main regimes; add indeterminate only if present)
    has_indeterminate = any("indeterminate" in c.classification.regimes for c in snapshot.companies)
    for rid, (label, desc) in _REGIME_METADATA.items():
        if rid == "indeterminate" and not has_indeterminate:
            continue
        nid = f"regime:{rid}"
        g.add_node(
            nid,
            id=nid,
            node_type="ProfitabilityRegime",
            label=label,
            description=desc,
        )

    # 3. Add AIRole nodes
    for role_id, role_def in sorted(taxonomy.roles.items()):
        nid = f"role:{role_id}"
        g.add_node(
            nid,
            id=nid,
            node_type="AIRole",
            label=role_def.label,
            primary_role=role_id,
            description=role_def.description,
        )

    # 4. Add Sector & Company nodes + structural edges
    for comp in sorted(snapshot.companies, key=lambda c: c.ticker):
        sec_nid = f"sector:{_slug(comp.gics_sector)}"
        if sec_nid not in g:
            g.add_node(
                sec_nid,
                id=sec_nid,
                node_type="Sector",
                label=comp.gics_sector,
                gics_sector=comp.gics_sector,
                description=f"GICS Sector: {comp.gics_sector}",
            )

        comp_nid = f"company:{comp.ticker}"
        g.add_node(
            comp_nid,
            id=comp_nid,
            node_type="Company",
            label=comp.name,
            ticker=comp.ticker,
            primary_role=comp.primary_role,
            gics_sector=comp.gics_sector,
            primary_regime=comp.classification.primary_regime,
            regimes=list(comp.classification.regimes),
            gaap_unprofitable=comp.classification.gaap_unprofitable,
            kl_flow_negative=comp.classification.kl_flow_negative,
            kl_cash_burner=comp.classification.kl_cash_burner,
            kl_distribution_dissaver=comp.classification.kl_distribution_dissaver,
            profitable_net_saver=comp.classification.profitable_net_saver,
            net_income=comp.kl.net_income,
            operating_income=comp.kl.operating_income,
            operating_margin=comp.kl.operating_margin,
            capex=comp.kl.capex,
            fcf_computed=comp.kl.fcf_computed,
            distributions=comp.kl.distributions,
            kl_net_balance=comp.kl.kl_net_balance,
            fiscal_period_end=comp.fields.fiscal_period_end,
            data_source=comp.fields.data_source,
            is_stale=comp.is_stale,
            ai_rationale=comp.ai_rationale,
            description=comp.ai_rationale,
        )

        # CLASSIFIED_AS
        for reg_id in comp.classification.regimes:
            reg_nid = f"regime:{reg_id}"
            eid = f"e:CLASSIFIED_AS:{comp.ticker}->{reg_id}"
            g.add_edge(comp_nid, reg_nid, key=eid, id=eid, edge_type="CLASSIFIED_AS", label="classified as")

        # OPERATES_IN_SECTOR
        eid_sec = f"e:OPERATES_IN_SECTOR:{comp.ticker}->{_slug(comp.gics_sector)}"
        g.add_edge(comp_nid, sec_nid, key=eid_sec, id=eid_sec, edge_type="OPERATES_IN_SECTOR", label="in sector")

        # HAS_AI_ROLE
        eid_role = f"e:HAS_AI_ROLE:{comp.ticker}->{comp.primary_role}"
        g.add_edge(
            comp_nid,
            f"role:{comp.primary_role}",
            key=eid_role,
            id=eid_role,
            edge_type="HAS_AI_ROLE",
            primary=True,
            label="primary AI role",
        )
        for sec_role in comp.secondary_roles:
            eid_srole = f"e:HAS_AI_ROLE:{comp.ticker}->{sec_role}"
            g.add_edge(
                comp_nid,
                f"role:{sec_role}",
                key=eid_srole,
                id=eid_srole,
                edge_type="HAS_AI_ROLE",
                primary=False,
                label="secondary AI role",
            )

        # DRIVES_KL_TERM
        kl = comp.kl
        if kl.capex is not None and kl.capex > 0:
            eid_i = f"e:DRIVES_KL_TERM:{comp.ticker}->I"
            g.add_edge(
                comp_nid,
                "klterm:I",
                key=eid_i,
                id=eid_i,
                edge_type="DRIVES_KL_TERM",
                weight=kl.capex,
                mapping="direct",
                label="CapEx (I)",
            )
        if kl.distributions_lower_bound is not None and kl.distributions_lower_bound > 0:
            eid_d = f"e:DRIVES_KL_TERM:{comp.ticker}->D"
            g.add_edge(
                comp_nid,
                "klterm:D",
                key=eid_d,
                id=eid_d,
                edge_type="DRIVES_KL_TERM",
                weight=kl.distributions_lower_bound,
                mapping="direct",
                label="Distributions (D)",
            )
        if kl.net_income is not None:
            eid_pi = f"e:DRIVES_KL_TERM:{comp.ticker}->PI"
            g.add_edge(
                comp_nid,
                "klterm:PI",
                key=eid_pi,
                id=eid_pi,
                edge_type="DRIVES_KL_TERM",
                weight=abs(kl.net_income),
                mapping="direct",
                label="GAAP Profit (Π)",
            )
        if kl.kl_net_balance is not None:
            eid_s = f"e:DRIVES_KL_TERM:{comp.ticker}->S"
            g.add_edge(
                comp_nid,
                "klterm:S",
                key=eid_s,
                id=eid_s,
                edge_type="DRIVES_KL_TERM",
                weight=abs(kl.kl_net_balance),
                mapping="interpretive",
                label="Net Balance (-S)",
            )

    # 5. Supply-chain & ecosystem links between active Company nodes
    for link in taxonomy.supplies_or_depends_on:
        if link.source in companies_map and link.target in companies_map:
            src_nid = f"company:{link.source}"
            dst_nid = f"company:{link.target}"
            customer_capex = companies_map[link.target].kl.capex
            eid = f"e:SUPPLIES_OR_DEPENDS_ON:{link.source}->{link.target}"
            g.add_edge(
                src_nid,
                dst_nid,
                key=eid,
                id=eid,
                edge_type="SUPPLIES_OR_DEPENDS_ON",
                weight=customer_capex,
                label="supplies",
                rationale=link.rationale,
                source_url=link.source_url,
            )

    for eco in taxonomy.ai_ecosystem_links:
        if eco.source in companies_map and eco.target in companies_map:
            src_nid = f"company:{eco.source}"
            dst_nid = f"company:{eco.target}"
            eid = f"e:AI_ECOSYSTEM_LINK:{eco.source}->{eco.target}:{eco.relation}"
            g.add_edge(
                src_nid,
                dst_nid,
                key=eid,
                id=eid,
                edge_type="AI_ECOSYSTEM_LINK",
                relation=eco.relation,
                label=eco.relation,
                rationale=eco.rationale,
                source_url=eco.source_url,
            )

    # 6. Verbalizations & deterministic graph_version
    node_texts: dict[str, str] = {}
    for nid in sorted(g.nodes):
        node_texts[nid] = verbalize_node(nid, dict(g.nodes[nid]))

    edge_texts: dict[str, str] = {}
    edge_lookup: dict[str, tuple[str, str, str]] = {}
    hash_edges: list[dict[str, Any]] = []
    for src, dst, key, data in sorted(g.edges(keys=True, data=True), key=lambda x: str(x[2])):
        eid = str(data.get("id", key))
        edge_texts[eid] = verbalize_edge(src, dst, eid, dict(data), g)
        edge_lookup[eid] = (src, dst, str(key))
        hash_edges.append({"id": eid, "src": src, "dst": dst, "type": data.get("edge_type"), "weight": data.get("weight")})

    hash_nodes = [
        {"id": nid, "type": g.nodes[nid].get("node_type"), "regimes": g.nodes[nid].get("regimes", []), "ni": g.nodes[nid].get("net_income"), "kl": g.nodes[nid].get("kl_net_balance")}
        for nid in sorted(g.nodes)
    ]
    digest_payload = json.dumps({"run_id": snapshot.run_id, "nodes": hash_nodes, "edges": hash_edges}, sort_keys=True)
    graph_version = hashlib.sha256(digest_payload.encode("utf-8")).hexdigest()[:16]

    return GraphContext(
        graph=g,
        run_id=snapshot.run_id,
        graph_version=graph_version,
        fetched_at=snapshot.created_at,
        sp500_count=snapshot.sp500_count,
        companies=companies_map,
        constituents_by_ticker=constituents_map,
        taxonomy=taxonomy,
        node_texts=node_texts,
        edge_texts=edge_texts,
        edge_lookup=edge_lookup,
    )
