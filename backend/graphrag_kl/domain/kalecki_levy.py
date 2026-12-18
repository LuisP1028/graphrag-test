"""Pure Kalecki-Levy profit equation math and 3-valued Kleene classification."""

from __future__ import annotations

import math

from graphrag_kl.domain.models import (
    Classification,
    FinancialFields,
    KLComponents,
    MethodologyDTO,
    RegimeId,
)

IDENTITY_LATEX = r"\Pi_{\text{macro}} = I + D - S_h - S_g - S_f"
IDENTITY_TEXT = "Corporate Profits (Π) = Net Private Investment (I) + Dividends & Buybacks (D) - Household Saving (Sh) - Government Saving (Sg) - Foreign Saving (Sf)"
IDENTITY_NOTE = (
    "The Kalecki-Levy profit equation is a macroeconomic sectoral accounting identity rather than a standalone "
    "single-firm GAAP income-statement formula. Each S&P 500 AI firm is mapped transparently by its investment "
    "outflows (I_i), shareholder distributions (D_i), GAAP profit (Π_i^GAAP), and Kalecki-Levy net financial balance "
    "(KL_Net_Balance_i = OCF_i - CapEx_i - D_i = FCF_i - D_i)."
)

TERMS: list[dict[str, str]] = [
    {
        "id": "I",
        "symbol": "I",
        "name": "Net Private Investment",
        "mapping": "direct",
        "description": "Firm CapEx outflows (I_i) and Net Investment (CapEx - D&A) inject spending into upstream AI hardware and cloud suppliers.",
    },
    {
        "id": "D",
        "symbol": "D",
        "name": "Dividends & Distributions",
        "mapping": "direct",
        "description": "Dividends Paid + Share Repurchases (D_i) distribute corporate cash to shareholders and reduce corporate net financial saving.",
    },
    {
        "id": "PI",
        "symbol": "Π",
        "name": "Corporate Profits",
        "mapping": "direct",
        "description": "Aggregate corporate profits sustained by investment and distribution flows; contrasted with firm-level TTM GAAP Net & Operating Income.",
    },
    {
        "id": "S",
        "symbol": "-S",
        "name": "Non-Business Savings (Sh + Sg + Sf)",
        "mapping": "interpretive",
        "description": "Macro household, government, and foreign saving leakages in the sectoral identity; firms with negative KL_Net_Balance act as net cash injectors (dissavers).",
    },
]

FIRM_MAPPING: list[dict[str, str]] = [
    {
        "metric": "Firm Investment Flow (I_i)",
        "formula": "CapEx_i (and Net Investment_i = CapEx_i - D&A_i; R&D tracked separately)",
        "role": "Direct capital expenditure outflow feeding AI infrastructure supply chains",
    },
    {
        "metric": "Shareholder Distributions (D_i)",
        "formula": "Dividends Paid_i + Share Repurchases_i",
        "role": "Cash returned to equity holders; partial reports preserve exact monotonic lower bound",
    },
    {
        "metric": "Computed Free Cash Flow (FCF_i)",
        "formula": "Operating Cash Flow_i - CapEx_i",
        "role": "Internal cash generation remaining after capital investment",
    },
    {
        "metric": "Kalecki-Levy Net Financial Balance (KL_Net_Balance_i)",
        "formula": "OCF_i - CapEx_i - D_i = FCF_i - D_i",
        "role": "Negative => net corporate dissaver / cash injector into AI CapEx cycle; Positive => net corporate saver",
    },
    {
        "metric": "Reported GAAP Profit (Π_i^GAAP)",
        "formula": "TTM GAAP Net Income_i and Operating Income_i",
        "role": "Conventional accrual profitability lens",
    },
]

LENSES: list[dict[str, str]] = [
    {
        "id": "gaap_unprofitable",
        "label": "GAAP Unprofitable",
        "criterion": "TTM GAAP Net Income < 0 OR Operating Income < 0",
        "meaning": "Accrual income-statement loss before or after taxes/interest.",
    },
    {
        "id": "kl_flow_negative",
        "label": "Kalecki-Levy CapEx-Flow Negative",
        "criterion": "FCF < 0 (Cash Burner) OR KL_Net_Balance < 0 (Distribution Dissaver)",
        "meaning": "CapEx and/or shareholder distributions exceed internal operating cash flow, injecting net cash into the AI ecosystem.",
    },
    {
        "id": "profitable_net_saver",
        "label": "Profitable Net Saver",
        "criterion": "GAAP Profitable (Net Income >= 0 & Op Income >= 0) AND KL_Net_Balance >= 0 & FCF >= 0",
        "meaning": "Self-funding AI peer accumulating net financial assets after CapEx and distributions.",
    },
]

MISSING_DATA_POLICY: list[dict[str, str]] = [
    {
        "tier": "yf_ttm",
        "rule": "Primary source: finite TTM income or cash-flow figure reported directly by yfinance.",
    },
    {
        "tier": "yf_sum_4q",
        "rule": "Fallback: contiguous 4-quarter sum ending within 5 days of fiscal_period_end with quarter gaps <= 100 days.",
    },
    {
        "tier": "row_absent_zero",
        "rule": "Applied strictly to dividends_paid or share_repurchases only when absent across all TTM, quarterly, and annual statements.",
    },
    {
        "tier": "missing",
        "rule": "Core fields (net_income, operating_income, OCF, CapEx) or partial distributions remain None (3-valued Kleene indeterminate; never coerced to 0).",
    },
]

AI_CLASSIFICATION_RULES: list[str] = [
    "Constituency is grounded live against Wikipedia S&P 500 constituents (table#constituents) intersected with curated AI universe roles.",
    "Five canonical AI roles: ai_semiconductors, hyperscalers_cloud, ai_servers_networking, enterprise_ai_software, ai_security_data.",
    "Single reporting currency USD enforced; non-USD statements are rejected rather than converted via guessed FX rates.",
]


def _finite(val: float | None) -> float | None:
    if val is None or not math.isfinite(val):
        return None
    return float(val)


def compute_components(fields: FinancialFields) -> KLComponents:
    """Compute Kalecki-Levy firm components with strict None propagation."""
    revenue = _finite(fields.revenue)
    net_income = _finite(fields.net_income)
    operating_income = _finite(fields.operating_income)
    ocf = _finite(fields.operating_cash_flow)
    raw_capex = _finite(fields.capital_expenditure)
    raw_da = _finite(fields.depreciation_amortization)
    raw_rd = _finite(fields.rd_expense)
    raw_div = _finite(fields.dividends_paid)
    raw_bb = _finite(fields.share_repurchases)
    fcf_reported = _finite(fields.fcf_reported)

    capex = abs(raw_capex) if raw_capex is not None else None
    da = abs(raw_da) if raw_da is not None else None
    rd = abs(raw_rd) if raw_rd is not None else None
    div = abs(raw_div) if raw_div is not None else None
    bb = abs(raw_bb) if raw_bb is not None else None

    net_investment = (capex - da) if (capex is not None and da is not None) else None

    if div is not None and bb is not None:
        distributions: float | None = div + bb
        distributions_lb: float | None = distributions
    elif div is not None:
        distributions = None
        distributions_lb = div
    elif bb is not None:
        distributions = None
        distributions_lb = bb
    else:
        distributions = None
        distributions_lb = None

    fcf_computed = (ocf - capex) if (ocf is not None and capex is not None) else None

    if fcf_computed is not None and fcf_reported is not None:
        denom = max(abs(fcf_reported), 1.0)
        fcf_discrepancy_pct: float | None = abs(fcf_computed - fcf_reported) / denom
    else:
        fcf_discrepancy_pct = None

    kl_net_balance = (
        (fcf_computed - distributions)
        if (fcf_computed is not None and distributions is not None)
        else None
    )

    operating_margin = (
        (operating_income / revenue)
        if (operating_income is not None and revenue is not None and abs(revenue) > 1e-9)
        else None
    )

    return KLComponents(
        revenue=revenue,
        net_income=net_income,
        operating_income=operating_income,
        operating_margin=operating_margin,
        operating_cash_flow=ocf,
        capex=capex,
        depreciation_amortization=da,
        net_investment=net_investment,
        rd_expense=rd,
        dividends_paid=div,
        share_repurchases=bb,
        distributions=distributions,
        distributions_lower_bound=distributions_lb,
        fcf_computed=fcf_computed,
        fcf_reported=fcf_reported,
        fcf_discrepancy_pct=fcf_discrepancy_pct,
        kl_net_balance=kl_net_balance,
    )


def classify(kl: KLComponents) -> Classification:
    """Apply 3-valued Kleene dual-lens profitability classification."""
    reasons: list[str] = []

    # 1. GAAP Unprofitable lens
    gaap_unprofitable: bool | None
    if (kl.net_income is not None and kl.net_income < 0.0) or (
        kl.operating_income is not None and kl.operating_income < 0.0
    ):
        gaap_unprofitable = True
    elif kl.net_income is not None and kl.operating_income is not None:
        gaap_unprofitable = False
    else:
        gaap_unprofitable = None
        if kl.net_income is None:
            reasons.append("missing_net_income")
        if kl.operating_income is None:
            reasons.append("missing_operating_income")

    # 2. Kalecki-Levy CapEx-Flow Negative lens (with monotonic lower bound)
    kl_cash_burner: bool | None
    if kl.fcf_computed is not None:
        kl_cash_burner = kl.fcf_computed < 0.0
    else:
        kl_cash_burner = None
        reasons.append("missing_fcf_computed")

    kl_flow_negative: bool | None
    kl_distribution_dissaver: bool | None

    if kl.fcf_computed is not None and kl.fcf_computed < 0.0:
        kl_flow_negative = True
        kl_distribution_dissaver = False
    elif kl.kl_net_balance is not None and kl.kl_net_balance < 0.0:
        kl_flow_negative = True
        kl_distribution_dissaver = True
    elif (
        kl.fcf_computed is not None
        and kl.distributions_lower_bound is not None
        and (kl.fcf_computed - kl.distributions_lower_bound) < 0.0
    ):
        # Monotonic lower bound proves KL_Net_Balance < 0 even if one distribution row is missing.
        kl_flow_negative = True
        kl_distribution_dissaver = True
    elif kl.fcf_computed is not None and kl.kl_net_balance is not None:
        kl_flow_negative = False
        kl_distribution_dissaver = False
    else:
        kl_flow_negative = None
        kl_distribution_dissaver = None
        if kl.fcf_computed is not None and kl.distributions is None:
            reasons.append("missing_distributions")

    # 3. Profitable Net Saver
    profitable_net_saver: bool | None
    if gaap_unprofitable is False and kl_flow_negative is False:
        profitable_net_saver = True
    elif gaap_unprofitable is True or kl_flow_negative is True:
        profitable_net_saver = False
    else:
        profitable_net_saver = None

    regimes: list[RegimeId] = []
    if gaap_unprofitable is True:
        regimes.append("gaap_unprofitable")
    if kl_flow_negative is True:
        regimes.append("kl_flow_negative")
    if profitable_net_saver is True:
        regimes.append("profitable_net_saver")
    if not regimes:
        regimes.append("indeterminate")

    primary_regime: RegimeId = regimes[0]

    return Classification(
        gaap_unprofitable=gaap_unprofitable,
        kl_flow_negative=kl_flow_negative,
        kl_cash_burner=kl_cash_burner,
        kl_distribution_dissaver=kl_distribution_dissaver,
        profitable_net_saver=profitable_net_saver,
        primary_regime=primary_regime,
        regimes=regimes,
        indeterminate_reasons=sorted(set(reasons)),
    )


def get_methodology() -> MethodologyDTO:
    return MethodologyDTO(
        identity_latex=IDENTITY_LATEX,
        identity_text=IDENTITY_TEXT,
        identity_note=IDENTITY_NOTE,
        terms=TERMS,
        firm_mapping=FIRM_MAPPING,
        lenses=LENSES,
        missing_data_policy=MISSING_DATA_POLICY,
        ai_classification_rules=AI_CLASSIFICATION_RULES,
    )
