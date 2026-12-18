"""Unit tests for Kalecki-Levy accounting math, 3-valued Kleene classification, and golden formatting."""

from __future__ import annotations

import json
from pathlib import Path

from graphrag_kl.domain.formatting import format_pct, format_usd, format_utc
from graphrag_kl.domain.kalecki_levy import classify, compute_components, get_methodology
from graphrag_kl.domain.models import FinancialFields


def test_golden_formatting(fixtures_dir: Path) -> None:
    golden = json.loads((fixtures_dir / "format_golden.json").read_text(encoding="utf-8"))
    for case in golden["usd"]:
        assert format_usd(case["input"]) == case["expected"]
    for case in golden["pct"]:
        assert format_pct(case["input"]) == case["expected"]
    for case in golden["utc"]:
        assert format_utc(case["input"]) == case["expected"]


def test_kalecki_levy_components_and_monotonic_lower_bound() -> None:
    # ORCL-like: positive NI, negative FCF, Div present, Buybacks None -> determinately kl_flow_negative
    fields = FinancialFields(
        revenue=64e9,
        net_income=18.92e9,
        operating_income=25.10e9,
        operating_cash_flow=46.94e9,
        capital_expenditure=-75.66e9,
        depreciation_amortization=10.88e9,
        dividends_paid=-5.94e9,
        share_repurchases=None,
        fcf_reported=-28.72e9,
    )
    kl = compute_components(fields)
    assert kl.capex == 75.66e9
    assert kl.fcf_computed is not None and round(kl.fcf_computed / 1e9, 2) == -28.72
    assert kl.distributions is None
    assert kl.distributions_lower_bound == 5.94e9
    assert kl.kl_net_balance is None

    cls = classify(kl)
    assert cls.gaap_unprofitable is False
    assert cls.kl_cash_burner is True
    assert cls.kl_flow_negative is True
    assert cls.profitable_net_saver is False
    assert cls.regimes == ["kl_flow_negative"]


def test_distribution_dissaver_monotonic_bound_with_positive_fcf() -> None:
    # FCF = +2B, Div = 5B, Buybacks = None -> FCF - lower_bound = -3B < 0 => kl_distribution_dissaver True
    fields = FinancialFields(
        revenue=20e9,
        net_income=3e9,
        operating_income=4e9,
        operating_cash_flow=5e9,
        capital_expenditure=3e9,
        dividends_paid=5e9,
        share_repurchases=None,
    )
    kl = compute_components(fields)
    cls = classify(kl)
    assert cls.kl_cash_burner is False
    assert cls.kl_flow_negative is True
    assert cls.kl_distribution_dissaver is True


def test_indeterminate_never_silently_zeroed() -> None:
    fields = FinancialFields(
        revenue=10e9,
        net_income=None,
        operating_income=1e9,
        operating_cash_flow=None,
        capital_expenditure=2e9,
    )
    kl = compute_components(fields)
    cls = classify(kl)
    assert cls.gaap_unprofitable is None
    assert cls.kl_flow_negative is None
    assert cls.profitable_net_saver is None
    assert cls.primary_regime == "indeterminate"
    assert "missing_net_income" in cls.indeterminate_reasons
    assert "missing_fcf_computed" in cls.indeterminate_reasons


def test_methodology_complete() -> None:
    m = get_methodology()
    assert "I + D" in m.identity_latex
    assert len(m.terms) == 4
    assert len(m.lenses) == 3
