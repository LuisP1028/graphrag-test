"""Non-overlapping, sign-preserving fact serialization and intent-scoped analytics."""

from __future__ import annotations

import re
from dataclasses import dataclass

from graphrag_kl.domain.formatting import format_pct, format_usd
from graphrag_kl.domain.models import CitationDTO, CompanySnapshot
from graphrag_kl.graph.builder import GraphContext
from graphrag_kl.rag.retriever import RetrievalResult

_SCALE_WORD_MAP: dict[str, str] = {
    "trillion": "T",
    "t": "T",
    "billion": "B",
    "b": "B",
    "million": "M",
    "m": "M",
    "thousand": "K",
    "k": "K",
}

_USD_RE = re.compile(
    r"(?P<minus>[-−–]?)\s*\$\s*(?P<num>\d+(?:,\d{3})*(?:\.\d+)?)\s*(?P<unit>trillion|billion|million|thousand|[TBMK])?(?![A-Za-z])",
    re.IGNORECASE,
)
_PCT_RE = re.compile(r"(?P<minus>[-−–]?)\s*(?P<num>\d+(?:\.\d+)?)\s*%")


def extract_numeric_keys(text: str) -> frozenset[str]:
    """Extract sign-preserving normalized currency and percentage keys from prose."""
    cleaned = text.replace("−", "-").replace("–", "-")
    keys: set[str] = set()

    for m in _USD_RE.finditer(cleaned):
        val = float(m.group("num").replace(",", ""))
        minus = bool(m.group("minus")) and abs(val) > 1e-12
        sign = "-" if minus else "+"
        raw_unit = (m.group("unit") or "").lower()
        unit = _SCALE_WORD_MAP.get(raw_unit, "")
        if unit:
            keys.add(f"USD:{sign}{val:.2f}{unit}")
        elif abs(val - round(val)) < 1e-9:
            keys.add(f"USD:{sign}{val:.0f}")
        else:
            keys.add(f"USD:{sign}{val:.2f}")

    for m in _PCT_RE.finditer(cleaned):
        val = float(m.group("num"))
        minus = bool(m.group("minus")) and abs(val) > 1e-12
        sign = "-" if minus else "+"
        keys.add(f"PCT:{sign}{val:.2f}%")

    return frozenset(keys)


@dataclass(frozen=True)
class FactLine:
    cite_id: str
    kind: str
    text: str
    numbers: frozenset[str]
    priority: int
    insertion_index: int
    owner_tickers: frozenset[str]
    node_id: str | None = None
    ticker: str | None = None
    label: str = ""
    metrics_summary: str = ""
    fiscal_period_end: str | None = None
    data_source: str | None = None

    def to_citation_dto(self) -> CitationDTO:
        return CitationDTO(
            cite_id=self.cite_id,
            kind=self.kind,  # type: ignore[arg-type]
            node_id=self.node_id,
            ticker=self.ticker,
            label=self.label or self.cite_id,
            metrics_summary=self.metrics_summary or self.text,
            fiscal_period_end=self.fiscal_period_end,
            data_source=self.data_source,
        )


@dataclass(frozen=True)
class FactSet:
    lines: tuple[FactLine, ...]
    by_cite_id: dict[str, FactLine]
    valid_cite_ids: frozenset[str]


def _company_regime_phrase(comp: CompanySnapshot) -> str:
    cls = comp.classification
    gaap_part = (
        "GAAP unprofitable"
        if cls.gaap_unprofitable is True
        else ("GAAP profitable" if cls.gaap_unprofitable is False else "GAAP indeterminate")
    )
    if cls.kl_cash_burner is True:
        kl_part = "Kalecki-Levy flow negative (cash burner)"
    elif cls.kl_distribution_dissaver is True:
        kl_part = "Kalecki-Levy flow negative (distribution dissaver)"
    elif cls.kl_flow_negative is False:
        kl_part = "Kalecki-Levy net saver"
    else:
        kl_part = "Kalecki-Levy indeterminate"
    return f"{gaap_part}; {kl_part}"


def _format_company_fact(
    comp: CompanySnapshot,
    *,
    priority: int,
    idx: int,
) -> FactLine:
    kl = comp.kl
    cite_id = f"T:{comp.ticker}"
    regime_phrase = _company_regime_phrase(comp)
    ni = format_usd(kl.net_income)
    oi = format_usd(kl.operating_income)
    om = format_pct(kl.operating_margin)
    capex = format_usd(kl.capex)
    ocf = format_usd(kl.operating_cash_flow)
    fcf = format_usd(kl.fcf_computed)

    dist_parts: list[str] = []
    if kl.distributions is not None:
        dist_parts.append(f"Distributions {format_usd(kl.distributions)}")
    elif kl.distributions_lower_bound is not None:
        dist_parts.append(f"Dividends {format_usd(kl.dividends_paid)}")
    if kl.kl_net_balance is not None:
        dist_parts.append(f"KL Net Balance {format_usd(kl.kl_net_balance)}")
    extra = f", {', '.join(dist_parts)}" if dist_parts else ""

    text = (
        f"[{cite_id}] {comp.name} ({comp.ticker}) [{comp.primary_role}]: {regime_phrase}. "
        f"Net Income {ni}, Op Income {oi} (margin {om}), CapEx {capex}, OCF {ocf}, FCF {fcf}{extra}."
    )
    summary = f"NI {ni} | OI {oi} ({om}) | CapEx {capex} | FCF {fcf}{extra}"
    return FactLine(
        cite_id=cite_id,
        kind="company",
        text=text,
        numbers=extract_numeric_keys(text),
        priority=priority,
        insertion_index=idx,
        owner_tickers=frozenset({comp.ticker}),
        node_id=f"company:{comp.ticker}",
        ticker=comp.ticker,
        label=f"{comp.name} ({comp.ticker})",
        metrics_summary=summary,
        fiscal_period_end=comp.fields.fiscal_period_end,
        data_source=comp.fields.data_source,
    )


def build_facts(
    retrieval: RetrievalResult,
    ctx: GraphContext,
    question: str,
) -> FactSet:
    """Build prioritized, non-overlapping fact lines and pre-computed Python analytics."""
    del question
    lines: list[FactLine] = []
    seen_cites: set[str] = set()
    idx = 0

    def _add(line: FactLine) -> None:
        nonlocal idx
        if line.cite_id not in seen_cites:
            seen_cites.add(line.cite_id)
            lines.append(line)
            idx += 1

    explicit_tickers: list[str] = []
    for nid in retrieval.explicit_company_nodes:
        data = ctx.graph.nodes.get(nid, {})
        ticker = data.get("ticker")
        if ticker and ticker in ctx.companies:
            explicit_tickers.append(ticker)
            _add(_format_company_fact(ctx.companies[ticker], priority=100, idx=idx))

    explicit_set = set(explicit_tickers)

    intents = retrieval.analysis.intents

    # Priority 96: Supply-chain and ecosystem edges (skip for pure dissaver-vs-burner cohort questions)
    candidate_edges: list[tuple[int, str, str, str, dict]] = []
    if not (intents.is_dissaver_vs_burner and not explicit_tickers):
        for eid in retrieval.subgraph.edge_ids:
            pair = ctx.edge_lookup.get(eid)
            if not pair:
                continue
            src, dst, key = pair
            data = ctx.graph.edges[src, dst, key]
            etype = data.get("edge_type")
            if etype not in {"SUPPLIES_OR_DEPENDS_ON", "AI_ECOSYSTEM_LINK"}:
                continue
            src_t = ctx.graph.nodes[src].get("ticker")
            dst_t = ctx.graph.nodes[dst].get("ticker")
            if not src_t or not dst_t:
                continue
            both_exp = 0 if (src_t in explicit_set and dst_t in explicit_set) else (1 if (src_t in explicit_set or dst_t in explicit_set) else 2)
            candidate_edges.append((both_exp, src_t, dst_t, eid, dict(data)))

        candidate_edges.sort(key=lambda item: (item[0], item[1], item[2]))
        for touches_exp, src_t, dst_t, _eid, data in candidate_edges[:6]:
            src_name = ctx.companies[src_t].name if src_t in ctx.companies else src_t
            dst_name = ctx.companies[dst_t].name if dst_t in ctx.companies else dst_t
            etype = data["edge_type"]
            cite_id = f"E:{src_t}->{dst_t}"
            if etype == "SUPPLIES_OR_DEPENDS_ON":
                text = f"[{cite_id}] {src_name} ({src_t}) supplies AI infrastructure to {dst_name} ({dst_t}) (SUPPLIES_OR_DEPENDS_ON)."
            else:
                rel = data.get("relation", "ecosystem")
                text = f"[{cite_id}] {src_name} ({src_t}) has {rel} link with {dst_name} ({dst_t}) (AI_ECOSYSTEM_LINK)."
            prio = 96 if touches_exp <= 1 else 75
            _add(
                FactLine(
                    cite_id=cite_id,
                    kind="edge",
                    text=text,
                    numbers=frozenset(),
                    priority=prio,
                    insertion_index=idx,
                    owner_tickers=frozenset({src_t, dst_t}),
                    label=f"{src_t} -> {dst_t} ({etype})",
                    metrics_summary=text,
                )
            )

    # Priority 92: Intent-scoped pre-computed analytics
    if intents.is_comparison and len(explicit_tickers) >= 2:
        comps = [ctx.companies[t] for t in explicit_tickers]
        ni_vals = [(c.kl.net_income, c.ticker) for c in comps if c.kl.net_income is not None]
        fcf_vals = [(c.kl.fcf_computed, c.ticker) for c in comps if c.kl.fcf_computed is not None]
        capex_vals = [(c.kl.capex, c.ticker) for c in comps if c.kl.capex is not None]
        parts: list[str] = []
        if len(ni_vals) >= 2:
            hi = max(ni_vals)
            lo = min(ni_vals)
            parts.append(
                f"{hi[1]} has higher Net Income ({format_usd(hi[0])}) than {lo[1]} ({format_usd(lo[0])})"
            )
        if len(fcf_vals) >= 2:
            hi = max(fcf_vals)
            lo = min(fcf_vals)
            parts.append(
                f"{hi[1]} has higher FCF ({format_usd(hi[0])}) than {lo[1]} ({format_usd(lo[0])})"
            )
        if len(capex_vals) >= 2:
            hi = max(capex_vals)
            lo = min(capex_vals)
            parts.append(
                f"{hi[1]} has larger CapEx ({format_usd(hi[0])}) than {lo[1]} ({format_usd(lo[0])})"
            )
        status_str = "; ".join(f"{c.ticker}: {_company_regime_phrase(c)}" for c in comps)
        text = f"[A:comparison] Deterministic comparison: {'; '.join(parts)}. Classifications: {status_str}."
        _add(
            FactLine(
                cite_id="A:comparison",
                kind="analytic",
                text=text,
                numbers=extract_numeric_keys(text),
                priority=92,
                insertion_index=idx,
                owner_tickers=frozenset(explicit_tickers),
                label="Deterministic Comparison",
                metrics_summary="; ".join(parts),
            )
        )

    if intents.is_supply_flow:
        anchor_supply_edges = [e for e in candidate_edges if e[0] == 0] or [e for e in candidate_edges if e[0] <= 1] or candidate_edges[:4]
        buyer_tickers = sorted({e[2] for e in anchor_supply_edges if e[2] in ctx.companies})
        supplier_tickers = sorted({e[1] for e in anchor_supply_edges if e[1] in ctx.companies})
        buyer_bits = [
            f"{t} (CapEx {format_usd(ctx.companies[t].kl.capex)}, FCF {format_usd(ctx.companies[t].kl.fcf_computed)})"
            for t in buyer_tickers[:4]
        ]
        sup_bits = [
            f"{t} (Net Income {format_usd(ctx.companies[t].kl.net_income)}, FCF {format_usd(ctx.companies[t].kl.fcf_computed)})"
            for t in supplier_tickers[:4]
        ]
        text = (
            f"[A:supply_capex] Supply-chain CapEx flow: Buyers {', '.join(buyer_bits)} connect to "
            f"upstream suppliers {', '.join(sup_bits)}."
        )
        _add(
            FactLine(
                cite_id="A:supply_capex",
                kind="analytic",
                text=text,
                numbers=extract_numeric_keys(text),
                priority=92,
                insertion_index=idx,
                owner_tickers=frozenset(buyer_tickers[:4] + supplier_tickers[:4]),
                label="Supply-Chain CapEx Rollup",
                metrics_summary=text,
            )
        )

    if intents.is_cohort_query or intents.is_dissaver_vs_burner or not explicit_tickers:
        all_comps = list(ctx.companies.values())
        gaap_list = sorted(
            [c for c in all_comps if c.classification.gaap_unprofitable is True],
            key=lambda c: c.kl.net_income if c.kl.net_income is not None else 0.0,
        )
        kl_list = sorted(
            [c for c in all_comps if c.classification.kl_flow_negative is True],
            key=lambda c: c.kl.kl_net_balance if c.kl.kl_net_balance is not None else (c.kl.fcf_computed or 0.0),
        )
        burners = sorted(
            [c for c in all_comps if c.classification.kl_cash_burner is True],
            key=lambda c: c.kl.fcf_computed if c.kl.fcf_computed is not None else 0.0,
        )
        dissavers = sorted(
            [c for c in all_comps if c.classification.kl_distribution_dissaver is True],
            key=lambda c: c.kl.kl_net_balance if c.kl.kl_net_balance is not None else 0.0,
        )

        if gaap_list:
            ex = ", ".join(
                f"{c.ticker} (Net Income {format_usd(c.kl.net_income)}, Op Margin {format_pct(c.kl.operating_margin)})"
                for c in gaap_list[:4]
            )
            text = f"[A:gaap_unprofitable] {len(gaap_list)} S&P 500 AI companies are GAAP unprofitable (Net Income < 0 or Op Income < 0): {ex}."
            _add(
                FactLine(
                    cite_id="A:gaap_unprofitable",
                    kind="analytic",
                    text=text,
                    numbers=extract_numeric_keys(text),
                    priority=92,
                    insertion_index=idx,
                    owner_tickers=frozenset(c.ticker for c in gaap_list[:4]),
                    label="GAAP Unprofitable Cohort",
                    metrics_summary=text,
                )
            )
        if kl_list and not intents.is_dissaver_vs_burner:
            ex = ", ".join(
                f"{c.ticker} (FCF {format_usd(c.kl.fcf_computed)}, CapEx {format_usd(c.kl.capex)})"
                for c in kl_list[:4]
            )
            text = f"[A:kl_flow_negative] {len(kl_list)} S&P 500 AI companies are Kalecki-Levy flow negative (FCF < 0 or KL_Net_Balance < 0): {ex}."
            _add(
                FactLine(
                    cite_id="A:kl_flow_negative",
                    kind="analytic",
                    text=text,
                    numbers=extract_numeric_keys(text),
                    priority=92,
                    insertion_index=idx,
                    owner_tickers=frozenset(c.ticker for c in kl_list[:4]),
                    label="Kalecki-Levy Flow Negative Cohort",
                    metrics_summary=text,
                )
            )
        if burners and (intents.is_dissaver_vs_burner or intents.is_cohort_query):
            ex = ", ".join(
                f"{c.ticker} (FCF {format_usd(c.kl.fcf_computed)}, CapEx {format_usd(c.kl.capex)})"
                for c in burners[:4]
            )
            text = f"[A:cash_burners] {len(burners)} CapEx cash burners have FCF < 0 (CapEx exceeds OCF): {ex}."
            _add(
                FactLine(
                    cite_id="A:cash_burners",
                    kind="analytic",
                    text=text,
                    numbers=extract_numeric_keys(text),
                    priority=92 if intents.is_dissaver_vs_burner else 88,
                    insertion_index=idx,
                    owner_tickers=frozenset(c.ticker for c in burners[:4]),
                    label="CapEx Cash Burners (FCF < 0)",
                    metrics_summary=text,
                )
            )
        if dissavers and (intents.is_dissaver_vs_burner or intents.is_cohort_query):
            ex = ", ".join(
                f"{c.ticker} (FCF {format_usd(c.kl.fcf_computed)}, KL Net Balance {format_usd(c.kl.kl_net_balance)})"
                for c in dissavers[:4]
            )
            text = f"[A:dist_dissavers] {len(dissavers)} distribution dissavers have FCF >= 0 but KL_Net_Balance < 0 (dividends and buybacks exceed FCF): {ex}."
            _add(
                FactLine(
                    cite_id="A:dist_dissavers",
                    kind="analytic",
                    text=text,
                    numbers=extract_numeric_keys(text),
                    priority=92 if intents.is_dissaver_vs_burner else 88,
                    insertion_index=idx,
                    owner_tickers=frozenset(c.ticker for c in dissavers[:4]),
                    label="Distribution Dissavers",
                    metrics_summary=text,
                )
            )

    # Priority 98 (if methodology query) or 86: compact identity reminder
    id_prio = 98 if intents.is_methodology else 86
    id_text = (
        "[M:identity] Macro Kalecki-Levy profit identity: Π = I + D - Sh - Sg - Sf. "
        "Firm KL_Net_Balance = OCF - CapEx - Distributions = FCF - Distributions."
    )
    _add(
        FactLine(
            cite_id="M:identity",
            kind="methodology",
            text=id_text,
            numbers=frozenset(),
            priority=id_prio,
            insertion_index=idx,
            owner_tickers=frozenset(),
            label="Kalecki-Levy Profit Identity",
            metrics_summary=id_text,
        )
    )

    # Priority 70: Semantic neighbor Company facts
    for nid in retrieval.subgraph.node_ids:
        data = ctx.graph.nodes.get(nid, {})
        if data.get("node_type") == "Company":
            ticker = data.get("ticker")
            if ticker and ticker not in explicit_set and ticker in ctx.companies:
                _add(_format_company_fact(ctx.companies[ticker], priority=70, idx=idx))

    # Priority 55: Regime definition lines
    regime_defs = [
        ("R:gaap_unprofitable", "regime:gaap_unprofitable", "GAAP Unprofitable Regime", "GAAP Unprofitable means TTM Net Income < 0 or Operating Income < 0 [R:gaap_unprofitable]."),
        ("R:kl_flow_negative", "regime:kl_flow_negative", "Kalecki-Levy Flow Negative Regime", "Kalecki-Levy Flow Negative means FCF < 0 (cash burner) or KL_Net_Balance < 0 (distribution dissaver) [R:kl_flow_negative]."),
    ]
    for cid, rnid, rlabel, rtext in regime_defs:
        _add(
            FactLine(
                cite_id=cid,
                kind="regime",
                text=rtext,
                numbers=frozenset(),
                priority=55,
                insertion_index=idx,
                owner_tickers=frozenset(),
                node_id=rnid,
                label=rlabel,
                metrics_summary=rtext,
            )
        )

    return FactSet(
        lines=tuple(lines),
        by_cite_id={fl.cite_id: fl for fl in lines},
        valid_cite_ids=frozenset(fl.cite_id for fl in lines),
    )
