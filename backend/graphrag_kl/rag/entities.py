"""Deterministic query entity extraction, user-mention ordering, and intent classification."""

from __future__ import annotations

import re
from dataclasses import dataclass

from graphrag_kl.graph.builder import GraphContext

DOMAIN_UPPER_STOPWORDS: frozenset[str] = frozenset(
    {
        "AI",
        "SP",
        "SP500",
        "GAAP",
        "KL",
        "FCF",
        "OCF",
        "CAPEX",
        "RD",
        "DA",
        "TTM",
        "USD",
        "GPU",
        "GPUS",
        "CPU",
        "CPUS",
        "ASIC",
        "ASICS",
        "HBM",
        "EDA",
        "SOC",
        "API",
        "LLM",
        "RAG",
        "MPS",
        "OCI",
        "AWS",
        "IT",
        "HR",
        "NI",
        "OI",
        "DIV",
        "BB",
        "LINK",
        "VS",
        "ID",
        "OR",
        "AND",
        "OF",
        "IN",
        "TO",
        "BY",
        "IS",
        "AS",
        "AT",
        "ON",
        "NO",
        "CRM",  # Wait: CRM is Salesforce! Do NOT put CRM in stopwords!
    }
) - {"CRM"}

PROSE_TITLE_STOPWORDS: frozenset[str] = frozenset(
    {
        "Which",
        "What",
        "Where",
        "When",
        "Who",
        "Why",
        "How",
        "Compare",
        "Explain",
        "Describe",
        "List",
        "Show",
        "Tell",
        "Identify",
        "Summarize",
        "Analyze",
        "Are",
        "Do",
        "Does",
        "Is",
        "The",
        "And",
        "For",
        "With",
        "From",
        "Into",
        "Using",
        "Based",
        "Between",
        "Versus",
        "Kalecki",
        "Levy",
        "Profit",
        "Equation",
        "Net",
        "Income",
        "Operating",
        "Cash",
        "Flow",
        "Free",
        "Balance",
        "Negative",
        "Positive",
        "Unprofitable",
        "Profitable",
        "Dissavers",
        "Dissaver",
        "Burners",
        "Burner",
        "Companies",
        "Company",
        "Businesses",
        "Business",
        "Supply",
        "Chain",
        "Hyperscalers",
        "Hyperscaler",
        "Semiconductors",
        "Semiconductor",
        "Software",
        "Security",
        "Servers",
        "Networking",
        "Cloud",
        "Enterprise",
        "Dividends",
        "Buybacks",
        "Repurchases",
        "Distributions",
        "Investment",
        "Savings",
        "Saving",
        "Sector",
        "Regime",
    }
)

SCALE_STOPWORDS: frozenset[str] = frozenset({"T", "B", "M", "K", "USD"})

_ROLE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "role:ai_semiconductors": ("semiconductor", "chip", "gpu", "silicon", "foundry", "eda", "hbm"),
    "role:hyperscalers_cloud": ("hyperscaler", "cloud", "data center", "datacenter", "oci", "azure", "aws"),
    "role:ai_servers_networking": ("server", "rack", "networking", "switch", "interconnect", "liquid cooling"),
    "role:enterprise_ai_software": ("enterprise software", "saas", "copilot", "agentic", "workflow"),
    "role:ai_security_data": ("security", "cybersecurity", "observability", "telemetry", "threat"),
}

_REGIME_KEYWORDS: dict[str, tuple[str, ...]] = {
    "regime:gaap_unprofitable": ("gaap unprofitable", "net loss", "negative net income", "operating loss", "unprofitable"),
    "regime:kl_flow_negative": ("kalecki", "levy", "flow negative", "dissaver", "cash burner", "capex-flow", "negative fcf", "negative free cash"),
    "regime:profitable_net_saver": ("net saver", "profitable", "self-funding"),
}

_TERM_KEYWORDS: dict[str, tuple[str, ...]] = {
    "klterm:I": ("capex", "capital expenditure", "investment"),
    "klterm:D": ("dividend", "buyback", "repurchase", "distribution"),
    "klterm:PI": ("corporate profit", "aggregate profit", "profit equation"),
    "klterm:S": ("saving", "dissaver", "net balance", "kl_net_balance"),
}


@dataclass(frozen=True)
class QueryIntent:
    is_comparison: bool
    is_supply_flow: bool
    is_cohort_query: bool
    is_dissaver_vs_burner: bool
    is_methodology: bool


@dataclass(frozen=True)
class QueryAnalysis:
    ai_universe: list[str]
    concept_nodes: list[str]
    sp500_not_ai: list[str]
    unmatched_capitalized: list[str]
    intents: QueryIntent


def _detect_intents(q_lower: str, ai_count: int) -> QueryIntent:
    is_comparison = (
        ai_count >= 2
        or any(w in q_lower for w in ("compare", "comparison", "versus", " vs ", "difference between", "higher", "lower"))
    )
    is_dissaver_vs_burner = any(
        w in q_lower for w in ("dissaver", "burner", "cash burner", "distribution dissaver", "distinguish")
    )
    is_supply_flow = (
        not is_dissaver_vs_burner
        and any(
            w in q_lower
            for w in ("supply", "supplier", "suppliers", "depends", "connect", "customer", "upstream", "downstream", "->", "ecosystem", "capex flow")
        )
    )
    is_cohort_query = any(
        w in q_lower
        for w in ("which", "list", "identify", "unprofitable", "flow negative", "all ", "cohort", "companies", "businesses")
    )
    is_methodology = any(
        w in q_lower
        for w in ("equation", "identity", "formula", "methodology", "kalecki", "levy", "operationalize", "macroeconomic", "how is")
    )
    return QueryIntent(
        is_comparison=is_comparison,
        is_supply_flow=is_supply_flow,
        is_cohort_query=is_cohort_query,
        is_dissaver_vs_burner=is_dissaver_vs_burner,
        is_methodology=is_methodology,
    )


def analyze_query(question: str, ctx: GraphContext) -> QueryAnalysis:
    """Parse question for ordered AI company anchors, concepts, non-AI S&P 500 firms, and unknown entities."""
    q_lower = question.lower()
    company_hits: dict[str, int] = {}
    matched_spans: list[tuple[int, int]] = []

    # 1. Exact ticker matches (case-sensitive for bare tokens, or $TICKER)
    for m in re.finditer(r"(?<![A-Za-z0-9])\$?([A-Z]{2,5}(?:-[A-Z])?)(?![A-Za-z0-9])", question):
        sym = m.group(1)
        if sym in ctx.companies:
            nid = f"company:{sym}"
            company_hits.setdefault(nid, m.start())
            matched_spans.append((m.start(), m.end()))

    # 2. Word-boundary company name and alias matches (longer aliases first)
    alias_pairs: list[tuple[str, str]] = []
    for ticker, comp in ctx.companies.items():
        alias_pairs.append((comp.name, ticker))
        short_name = re.sub(r",?\s+(Inc\.|Corp\.|Corporation|Platforms|Technologies|Systems|Holdings|Group)$", "", comp.name, flags=re.I).strip()
        if short_name and len(short_name) >= 3:
            alias_pairs.append((short_name, ticker))
        tax_entry = ctx.taxonomy.companies.get(ticker)
        if tax_entry:
            for alias in tax_entry.aliases:
                alias_pairs.append((alias, ticker))

    alias_pairs.sort(key=lambda pair: len(pair[0]), reverse=True)
    for alias, ticker in alias_pairs:
        pattern = re.compile(rf"(?<![A-Za-z0-9]){re.escape(alias)}(?![A-Za-z0-9])", re.IGNORECASE)
        for m in pattern.finditer(question):
            nid = f"company:{ticker}"
            if nid not in company_hits or m.start() < company_hits[nid]:
                company_hits[nid] = m.start()
            matched_spans.append((m.start(), m.end()))

    ordered_ai = [nid for nid, _pos in sorted(company_hits.items(), key=lambda kv: kv[1])]

    # 3. Concept nodes (roles, regimes, KL terms)
    concept_nodes: list[str] = []
    for map_dict in (_ROLE_KEYWORDS, _REGIME_KEYWORDS, _TERM_KEYWORDS):
        for nid, kws in map_dict.items():
            if nid in ctx.graph and any(kw in q_lower for kw in kws):
                concept_nodes.append(nid)

    # 4. Non-AI S&P 500 constituents
    sp500_not_ai: list[str] = []
    seen_non_ai: set[str] = set()
    for m in re.finditer(r"(?<![A-Za-z0-9])\$?([A-Z]{2,5}(?:-[A-Z])?)(?![A-Za-z0-9])", question):
        sym = m.group(1)
        if sym not in ctx.companies and sym in ctx.constituents_by_ticker and sym not in DOMAIN_UPPER_STOPWORDS:
            if sym not in seen_non_ai:
                seen_non_ai.add(sym)
                sp500_not_ai.append(sym)
                matched_spans.append((m.start(), m.end()))

    for sym, member in ctx.constituents_by_ticker.items():
        if sym in ctx.companies or sym in seen_non_ai:
            continue
        short = re.sub(r",?\s+(Inc\.|Corp\.|Corporation|Co\.|Company|Holdings|Group)$", "", member.name, flags=re.I).strip()
        if len(short) >= 4 and re.search(rf"(?<![A-Za-z0-9]){re.escape(short)}(?![A-Za-z0-9])", question, re.I):
            seen_non_ai.add(sym)
            sp500_not_ai.append(sym)

    # 5. Unmatched capitalized proper nouns or unknown ticker symbols
    def _overlaps(start: int, end: int) -> bool:
        return any(s <= start and end <= e for s, e in matched_spans)

    unmatched_capitalized: list[str] = []
    seen_unmatched: set[str] = set()
    for m in re.finditer(r"(?<![A-Za-z0-9])\$?([A-Z][A-Za-z0-9-]{1,18})(?![A-Za-z0-9])", question):
        if _overlaps(m.start(), m.end()):
            continue
        tok = m.group(1)
        if tok in DOMAIN_UPPER_STOPWORDS or tok.upper() in DOMAIN_UPPER_STOPWORDS or tok in PROSE_TITLE_STOPWORDS or tok in SCALE_STOPWORDS:
            continue
        if "-" in tok and all(
            part in PROSE_TITLE_STOPWORDS or part.upper() in DOMAIN_UPPER_STOPWORDS
            for part in tok.split("-")
        ):
            continue
        if tok.upper() in ctx.companies or tok.upper() in seen_non_ai:
            continue
        if tok in {"S&P", "500"}:
            continue
        # Only flag all-caps 2-5 char ticker-like tokens OR capitalized unknown entities mid-sentence / unknown proper nouns
        is_ticker_shape = tok.isupper() and 2 <= len(tok) <= 5
        is_mid_proper = m.start() > 0 and tok[0].isupper() and any(ch.islower() for ch in tok)
        is_mixed_brand = any(ch.isupper() for ch in tok[1:])
        if is_ticker_shape or is_mid_proper or is_mixed_brand:
            if tok not in seen_unmatched:
                seen_unmatched.add(tok)
                unmatched_capitalized.append(tok)

    intents = _detect_intents(q_lower, len(ordered_ai))
    return QueryAnalysis(
        ai_universe=ordered_ai,
        concept_nodes=concept_nodes,
        sp500_not_ai=sp500_not_ai,
        unmatched_capitalized=unmatched_capitalized,
        intents=intents,
    )


def match_entities(question: str, ctx: GraphContext) -> QueryAnalysis:
    """Alias for `analyze_query`."""
    return analyze_query(question, ctx)
