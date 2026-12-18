"""Unit tests for Round 3 Pivot GraphRAG entities, non-overlapping facts, prompt packing, and sign/entity grounding."""

from __future__ import annotations

from graphrag_kl.graph.builder import GraphContext
from graphrag_kl.rag.entities import analyze_query
from graphrag_kl.rag.facts import build_facts, extract_numeric_keys
from graphrag_kl.rag.grounding import validate
from graphrag_kl.rag.prompt import build_messages
from graphrag_kl.rag.retriever import RetrievalResult
from graphrag_kl.graph.traversal import expand_subgraph


class _StubTokenizer:
    def apply_chat_template(self, messages, tokenize=False, add_generation_prompt=True):
        del tokenize, add_generation_prompt
        return "\n".join(m["content"] for m in messages)

    def encode(self, text, add_special_tokens=False):
        del add_special_tokens
        return text.split()


def test_analyze_query_preserves_mention_order_and_ignores_stopwords(sample_graph: GraphContext) -> None:
    a1 = analyze_query("Compare ORCL and INTC under Kalecki-Levy CapEx flow.", sample_graph)
    assert a1.ai_universe == ["company:ORCL", "company:INTC"]
    assert a1.intents.is_comparison is True
    assert a1.unmatched_capitalized == []

    a2 = analyze_query("Compare INTC and ORCL under GAAP profitability.", sample_graph)
    assert a2.ai_universe == ["company:INTC", "company:ORCL"]

    a3 = analyze_query("What is AAPL's Kalecki-Levy balance and AcmeAI FCF?", sample_graph)
    assert a3.ai_universe == []
    assert "AAPL" in a3.sp500_not_ai
    assert "AcmeAI" in a3.unmatched_capitalized


def test_sign_preserving_numeric_keys() -> None:
    neg = extract_numeric_keys("FCF -$28.72B and Op Margin -1.26% and CapEx $13.7 billion")
    assert "USD:-28.72B" in neg
    assert "USD:+28.72B" not in neg
    assert "PCT:-1.26%" in neg
    assert "USD:+13.70B" in neg


def test_facts_priority_and_prompt_budget_packing(sample_graph: GraphContext) -> None:
    q = "Compare INTC and ORCL under GAAP profitability and Kalecki-Levy CapEx cash flow."
    analysis = analyze_query(q, sample_graph)
    sub = expand_subgraph(
        sample_graph.graph,
        analysis.ai_universe,
        explicit_anchors=set(analysis.ai_universe),
    )
    ret = RetrievalResult(
        analysis=analysis,
        explicit_company_nodes=tuple(analysis.ai_universe),
        semantic_hits=[],
        subgraph=sub,
    )
    factset = build_facts(ret, sample_graph, q)
    cite_ids = [fl.cite_id for fl in factset.lines]
    assert "T:INTC" in cite_ids
    assert "T:ORCL" in cite_ids
    assert "A:comparison" in cite_ids

    # Ensure single-entity non-overlapping lines: T:INTC must not contain ORCL's -$28.72B
    assert "-$28.72B" not in factset.by_cite_id["T:INTC"].text
    assert "-$12.03B" not in factset.by_cite_id["T:ORCL"].text

    bundle = build_messages(q, factset, [], _StubTokenizer(), budget=640, max_lines=9)
    packed_ids = [fl.cite_id for fl in bundle.selected_lines]
    assert packed_ids[0] == "T:INTC"
    assert packed_ids[1] == "T:ORCL"
    assert "A:comparison" in packed_ids


def test_grounding_catches_sign_drop_fabricated_ticker_and_cross_entity_swap(sample_graph: GraphContext) -> None:
    q = "Compare INTC and ORCL."
    analysis = analyze_query(q, sample_graph)
    sub = expand_subgraph(sample_graph.graph, analysis.ai_universe, explicit_anchors=set(analysis.ai_universe))
    ret = RetrievalResult(
        analysis=analysis,
        explicit_company_nodes=tuple(analysis.ai_universe),
        semantic_hits=[],
        subgraph=sub,
    )
    factset = build_facts(ret, sample_graph, q)
    packed = tuple(fl for fl in factset.lines if fl.cite_id in {"T:INTC", "T:ORCL", "A:comparison"})
    known = frozenset(sample_graph.companies.keys())

    # 1. Clean canonical response passes
    good = (
        "Intel (INTC) is GAAP unprofitable with Net Income -$12.03B and FCF $3.77B [T:INTC]. "
        "Oracle (ORCL) is GAAP profitable with Net Income $18.92B but FCF -$28.72B [T:ORCL]. "
        "ORCL has higher Net Income ($18.92B) than INTC (-$12.03B) [A:comparison]."
    )
    grd_ok = validate(good, factset, packed, known_ai_tickers=known)
    assert grd_ok.status == "ok"
    assert grd_ok.cited_ids == ["T:INTC", "T:ORCL", "A:comparison"]

    # 2. Missing minus sign ($28.72B instead of -$28.72B) fails grounding
    sign_drop = "Oracle (ORCL) has FCF $28.72B [T:ORCL]."
    grd_sign = validate(sign_drop, factset, packed, known_ai_tickers=known)
    assert grd_sign.status == "warning"
    assert "USD:+28.72B" in grd_sign.ungrounded_numbers

    # 3. Fabricated ticker DQL fails grounding
    fab = "DQL and INTC have Net Income -$12.03B [T:INTC]."
    grd_fab = validate(fab, factset, packed, known_ai_tickers=known)
    assert grd_fab.status == "warning"
    assert "DQL" in grd_fab.fabricated_tickers

    # 4. Cross-entity swap (ORCL attributed INTC's $3.77B) fails misattributed_claims
    swap = "Oracle (ORCL) has FCF $3.77B [T:ORCL]."
    grd_swap = validate(swap, factset, packed, known_ai_tickers=known)
    assert grd_swap.status == "warning"
    assert any("ORCL" in c and "3.77B" in c for c in grd_swap.misattributed_claims)
