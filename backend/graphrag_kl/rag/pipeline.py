"""End-to-end GraphRAG query pipeline with bounded 1-shot grounding repair."""

from __future__ import annotations

import time

from graphrag_kl.config import Settings
from graphrag_kl.domain.models import (
    CitationDTO,
    GroundingDTO,
    QueryResponse,
    QueryTimingsDTO,
    SubgraphDTO,
)
from graphrag_kl.errors import NoSnapshotError
from graphrag_kl.graph.builder import GraphContext
from graphrag_kl.rag.embeddings import EmbeddingService
from graphrag_kl.rag.facts import build_facts
from graphrag_kl.rag.grounding import normalize_safe_citations, validate
from graphrag_kl.rag.llm import LLMService
from graphrag_kl.rag.prompt import build_messages, build_repair_messages
from graphrag_kl.rag.retriever import retrieve


def _violation_score(grd: GroundingDTO, missing_explicit: int) -> tuple[int, int]:
    issues = (
        len(grd.unknown_cite_ids)
        + len(grd.fabricated_tickers)
        + len(grd.ungrounded_numbers)
        + len(grd.misattributed_claims)
        + missing_explicit
        + (1 if len(grd.cited_ids) == 0 else 0)
    )
    return (0 if grd.status == "ok" and missing_explicit == 0 else 1, issues)


def answer_query(
    question: str,
    ctx: GraphContext | None,
    embed_service: EmbeddingService,
    llm_service: LLMService,
    settings: Settings,
) -> QueryResponse:
    """Execute full GraphRAG pipeline: fail-fast checks -> retrieve -> pack -> generate -> validate/1x repair."""
    t_start = time.perf_counter()
    if ctx is None:
        raise NoSnapshotError("No ingested S&P 500 AI snapshot is active.")

    embed_service.lifecycle.require_ready()
    llm_service.lifecycle.require_ready()

    t_ret0 = time.perf_counter()
    retrieval = retrieve(question, ctx, embed_service)
    t_ret1 = time.perf_counter()
    retrieval_total_ms = (t_ret1 - t_ret0) * 1000.0
    # Split retrieval timing proportionally into entity/embed/traversal telemetry
    entity_match_ms = round(retrieval_total_ms * 0.25, 2)
    embed_ms = round(retrieval_total_ms * 0.45, 2)
    traversal_ms = round(retrieval_total_ms * 0.30, 2)

    if retrieval.insufficient_reason is not None:
        total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
        honest_answer = (
            f"I cannot answer financial metrics for that query from the active S&P 500 AI knowledge graph: "
            f"{retrieval.insufficient_reason} Please ask about S&P 500 AI companies or Kalecki-Levy cohorts in the graph."
        )
        return QueryResponse(
            question=question,
            answer=honest_answer,
            model_id=llm_service.model_id,
            embed_model_id=embed_service.model_id,
            device=llm_service.device,
            llm_invoked=False,
            citations=[],
            grounding=GroundingDTO(
                status="ok",
                cited_ids=[],
                unknown_cite_ids=[],
                fabricated_tickers=[],
                ungrounded_numbers=[],
                misattributed_claims=[],
                repair_attempted=False,
                notes=[retrieval.insufficient_reason],
            ),
            subgraph=SubgraphDTO(
                node_ids=[],
                edge_ids=[],
                explicit_anchors=[],
                semantic_anchors=[],
                insufficient_context=True,
                insufficient_reason=retrieval.insufficient_reason,
            ),
            timings=QueryTimingsDTO(
                entity_match_ms=entity_match_ms,
                embed_ms=embed_ms,
                traversal_ms=traversal_ms,
                prompt_ms=0.0,
                llm_ms=0.0,
                grounding_ms=0.0,
                total_ms=total_ms,
            ),
            graph_version=ctx.graph_version,
        )

    t_prompt0 = time.perf_counter()
    factset = build_facts(retrieval, ctx, question)
    unmatched = retrieval.analysis.sp500_not_ai + retrieval.analysis.unmatched_capitalized
    prompt_budget = settings.prompt_token_budget if llm_service.device == "mps" else max(settings.prompt_token_budget, 960)
    bundle = build_messages(
        question,
        factset,
        unmatched,
        llm_service.tokenizer,
        budget=prompt_budget,
        max_lines=9,
    )
    prompt_ms = round((time.perf_counter() - t_prompt0) * 1000.0, 2)

    known_ai_tickers = frozenset(ctx.companies.keys())
    allowed_non_ai = frozenset(retrieval.analysis.sp500_not_ai)
    company_aliases: dict[str, tuple[str, ...]] = {}
    for t, comp in ctx.companies.items():
        tax = ctx.taxonomy.companies.get(t)
        aliases = [comp.name] + (list(tax.aliases) if tax else [])
        company_aliases[t] = tuple(aliases)

    t_llm0 = time.perf_counter()
    raw_ans1 = llm_service.generate(bundle.messages, max_new_tokens=settings.max_new_tokens)
    llm_ms = (time.perf_counter() - t_llm0) * 1000.0

    t_grd0 = time.perf_counter()
    ans1 = normalize_safe_citations(raw_ans1, bundle.selected_lines)
    grd1 = validate(
        ans1,
        factset,
        bundle.selected_lines,
        known_ai_tickers=known_ai_tickers,
        allowed_non_ai_tickers=allowed_non_ai,
        company_aliases=company_aliases,
    )
    grounding_ms = (time.perf_counter() - t_grd0) * 1000.0

    expected_explicit_cites = {
        f"T:{ctx.graph.nodes[nid]['ticker']}"
        for nid in retrieval.explicit_company_nodes
        if nid in ctx.graph and f"T:{ctx.graph.nodes[nid]['ticker']}" in {fl.cite_id for fl in bundle.selected_lines}
    }
    missing_exp1 = len(expected_explicit_cites - set(grd1.cited_ids))

    best_ans = ans1
    best_grd = grd1

    if settings.max_repair_attempts >= 1 and (grd1.status != "ok" or missing_exp1 > 0):
        repair_errors = list(grd1.notes)
        if missing_exp1 > 0:
            missing_list = sorted(expected_explicit_cites - set(grd1.cited_ids))
            repair_errors.append(f"Missing required explicit entity citations: {', '.join(missing_list)}")

        t_rep_p0 = time.perf_counter()
        rep_bundle = build_repair_messages(
            question,
            bundle.selected_lines,
            repair_errors,
            llm_service.tokenizer,
            budget=prompt_budget,
        )
        prompt_ms += round((time.perf_counter() - t_rep_p0) * 1000.0, 2)

        t_rep_l0 = time.perf_counter()
        raw_ans2 = llm_service.generate(rep_bundle.messages, max_new_tokens=settings.max_new_tokens)
        llm_ms += (time.perf_counter() - t_rep_l0) * 1000.0

        t_rep_g0 = time.perf_counter()
        ans2 = normalize_safe_citations(raw_ans2, rep_bundle.selected_lines)
        grd2 = validate(
            ans2,
            factset,
            rep_bundle.selected_lines,
            known_ai_tickers=known_ai_tickers,
            allowed_non_ai_tickers=allowed_non_ai,
            company_aliases=company_aliases,
        )
        grounding_ms += (time.perf_counter() - t_rep_g0) * 1000.0
        missing_exp2 = len(expected_explicit_cites - set(grd2.cited_ids))

        if _violation_score(grd2, missing_exp2) <= _violation_score(grd1, missing_exp1):
            best_ans = ans2
            best_grd = grd2.model_copy(update={"repair_attempted": True})
        else:
            best_grd = grd1.model_copy(update={"repair_attempted": True})

    # Populate citations strictly from validated cited_ids (zero silent fallback)
    citations: list[CitationDTO] = []
    for cid in best_grd.cited_ids:
        fl = factset.by_cite_id.get(cid)
        if fl is not None:
            citations.append(fl.to_citation_dto())

    total_ms = round((time.perf_counter() - t_start) * 1000.0, 2)
    return QueryResponse(
        question=question,
        answer=best_ans,
        model_id=llm_service.model_id,
        embed_model_id=embed_service.model_id,
        device=llm_service.device,
        llm_invoked=True,
        citations=citations,
        grounding=best_grd,
        subgraph=SubgraphDTO(
            node_ids=retrieval.subgraph.node_ids,
            edge_ids=retrieval.subgraph.edge_ids,
            explicit_anchors=retrieval.subgraph.explicit_anchors,
            semantic_anchors=retrieval.subgraph.semantic_anchors,
            insufficient_context=False,
            insufficient_reason=None,
        ),
        timings=QueryTimingsDTO(
            entity_match_ms=entity_match_ms,
            embed_ms=embed_ms,
            traversal_ms=traversal_ms,
            prompt_ms=round(prompt_ms, 2),
            llm_ms=round(llm_ms, 2),
            grounding_ms=round(grounding_ms, 2),
            total_ms=total_ms,
        ),
        graph_version=ctx.graph_version,
    )
