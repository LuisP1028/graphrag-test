"""Hybrid entity + semantic + path-aware k-hop GraphRAG retriever."""

from __future__ import annotations

from dataclasses import dataclass

from graphrag_kl.graph.builder import GraphContext
from graphrag_kl.graph.traversal import SubgraphResult, expand_subgraph
from graphrag_kl.rag.embeddings import EmbeddingService, SemanticHit
from graphrag_kl.rag.entities import QueryAnalysis, analyze_query


@dataclass(frozen=True)
class RetrievalResult:
    analysis: QueryAnalysis
    explicit_company_nodes: tuple[str, ...]
    semantic_hits: list[SemanticHit]
    subgraph: SubgraphResult
    insufficient_reason: str | None = None


def retrieve(
    question: str,
    ctx: GraphContext,
    embed_service: EmbeddingService,
    *,
    top_k: int = 8,
    min_sim: float = 0.30,
) -> RetrievalResult:
    """Resolve query anchors via deterministic matching + MiniLM cosine search, then expand k-hop subgraph."""
    analysis = analyze_query(question, ctx)
    explicit_company_nodes = tuple(analysis.ai_universe)

    # Honest short-circuit when user asks specifically about non-AI S&P 500 or unknown entities
    if not analysis.ai_universe and (
        analysis.sp500_not_ai or analysis.unmatched_capitalized
    ) and not analysis.intents.is_cohort_query:
        parts: list[str] = []
        if analysis.sp500_not_ai:
            parts.append(
                f"Non-AI S&P 500 constituents outside the curated AI universe: {', '.join(analysis.sp500_not_ai)}"
            )
        if analysis.unmatched_capitalized:
            parts.append(
                f"Unrecognized or non-S&P-500 entities: {', '.join(analysis.unmatched_capitalized)}"
            )
        reason = "; ".join(parts) + "."
        return RetrievalResult(
            analysis=analysis,
            explicit_company_nodes=explicit_company_nodes,
            semantic_hits=[],
            subgraph=SubgraphResult(
                node_ids=[],
                edge_ids=[],
                explicit_anchors=[],
                semantic_anchors=[],
            ),
            insufficient_reason=reason,
        )

    semantic_hits: list[SemanticHit] = []
    if ctx.embedding_index is not None:
        q_vec = embed_service.encode([question])[0]
        semantic_hits = ctx.embedding_index.search(q_vec, top_k=top_k, min_sim=min_sim)

    if not analysis.ai_universe and not analysis.concept_nodes and not semantic_hits:
        return RetrievalResult(
            analysis=analysis,
            explicit_company_nodes=explicit_company_nodes,
            semantic_hits=[],
            subgraph=SubgraphResult(
                node_ids=[],
                edge_ids=[],
                explicit_anchors=[],
                semantic_anchors=[],
            ),
            insufficient_reason="No matching S&P 500 AI companies, Kalecki-Levy concepts, or semantic neighbors found in the graph.",
        )

    relevance: dict[str, float] = {}
    ordered_anchors: list[str] = []
    seen_anchors: set[str] = set()

    for nid in analysis.ai_universe + analysis.concept_nodes:
        if nid in ctx.graph and nid not in seen_anchors:
            seen_anchors.add(nid)
            ordered_anchors.append(nid)
            relevance[nid] = 2.0

    for hit in semantic_hits:
        if hit.kind == "node":
            cand_nodes = [hit.item_id]
        else:
            edge_pair = ctx.edge_lookup.get(hit.item_id)
            cand_nodes = [edge_pair[0], edge_pair[1]] if edge_pair else []
        for nid in cand_nodes:
            if nid in ctx.graph:
                relevance[nid] = max(relevance.get(nid, 0.0), min(1.0, hit.score))
                if nid not in seen_anchors:
                    seen_anchors.add(nid)
                    ordered_anchors.append(nid)

    explicit_set = set(analysis.ai_universe + analysis.concept_nodes)
    subgraph = expand_subgraph(
        ctx.graph,
        ordered_anchors,
        explicit_anchors=explicit_set,
        k=2,
        relevance=relevance,
        max_nodes=40,
        max_edges=90,
        hub_fanout=12,
    )

    return RetrievalResult(
        analysis=analysis,
        explicit_company_nodes=explicit_company_nodes,
        semantic_hits=semantic_hits,
        subgraph=subgraph,
        insufficient_reason=None,
    )
