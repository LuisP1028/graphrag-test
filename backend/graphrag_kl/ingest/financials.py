"""4-tier live financial statement extraction with strict USD and window checks."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

import pandas as pd
import yfinance as yf

from graphrag_kl.domain.models import FieldProvenance, FinancialFields
from graphrag_kl.errors import IngestionDataError

StatementKind = Literal["income", "cashflow"]


class StatementSource(Protocol):
    def ttm(self, kind: StatementKind) -> pd.DataFrame | None: ...
    def quarterly(self, kind: StatementKind) -> pd.DataFrame | None: ...
    def annual(self, kind: StatementKind) -> pd.DataFrame | None: ...
    def financial_currency(self) -> str | None: ...


class YFinanceSource:
    """Live yfinance statement adapter for a single ticker."""

    def __init__(self, ticker: str) -> None:
        self.ticker = ticker
        self._tk = yf.Ticker(ticker)

    def ttm(self, kind: StatementKind) -> pd.DataFrame | None:
        attr = "ttm_income_stmt" if kind == "income" else "ttm_cashflow"
        df = getattr(self._tk, attr, None)
        return df if isinstance(df, pd.DataFrame) and not df.empty else None

    def quarterly(self, kind: StatementKind) -> pd.DataFrame | None:
        attr = "quarterly_income_stmt" if kind == "income" else "quarterly_cashflow"
        df = getattr(self._tk, attr, None)
        return df if isinstance(df, pd.DataFrame) and not df.empty else None

    def annual(self, kind: StatementKind) -> pd.DataFrame | None:
        attr = "income_stmt" if kind == "income" else "cashflow"
        df = getattr(self._tk, attr, None)
        return df if isinstance(df, pd.DataFrame) and not df.empty else None

    def financial_currency(self) -> str | None:
        try:
            fi = self._tk.fast_info
            if fi is not None:
                cur = fi.get("currency")
                if isinstance(cur, str) and cur.strip():
                    return cur.strip().upper()
        except Exception:
            pass
        try:
            info = self._tk.info
            if isinstance(info, dict):
                cur = info.get("financialCurrency") or info.get("currency")
                if isinstance(cur, str) and cur.strip():
                    return cur.strip().upper()
        except Exception:
            pass
        return None


class RecordedFrameSource:
    """Deterministic in-memory statement source for recorded fixture tests."""

    def __init__(
        self,
        *,
        ttm_income: pd.DataFrame | None = None,
        ttm_cashflow: pd.DataFrame | None = None,
        quarterly_income: pd.DataFrame | None = None,
        quarterly_cashflow: pd.DataFrame | None = None,
        annual_income: pd.DataFrame | None = None,
        annual_cashflow: pd.DataFrame | None = None,
        currency: str | None = "USD",
    ) -> None:
        self._frames: dict[tuple[str, StatementKind], pd.DataFrame | None] = {
            ("ttm", "income"): ttm_income,
            ("ttm", "cashflow"): ttm_cashflow,
            ("quarterly", "income"): quarterly_income,
            ("quarterly", "cashflow"): quarterly_cashflow,
            ("annual", "income"): annual_income,
            ("annual", "cashflow"): annual_cashflow,
        }
        self._currency = currency

    def ttm(self, kind: StatementKind) -> pd.DataFrame | None:
        return self._frames[("ttm", kind)]

    def quarterly(self, kind: StatementKind) -> pd.DataFrame | None:
        return self._frames[("quarterly", kind)]

    def annual(self, kind: StatementKind) -> pd.DataFrame | None:
        return self._frames[("annual", kind)]

    def financial_currency(self) -> str | None:
        return self._currency


@dataclass(frozen=True)
class ExtractedFinancials:
    fields: FinancialFields


def normalize_outflow(value: float) -> float:
    return abs(float(value))


_FIELD_SPECS: dict[str, tuple[StatementKind, tuple[str, ...], bool]] = {
    "revenue": ("income", ("Total Revenue", "Operating Revenue", "Revenue"), False),
    "net_income": (
        "income",
        (
            "Net Income",
            "Net Income Common Stockholders",
            "Net Income From Continuing Operation Net Minority Interest",
        ),
        False,
    ),
    "operating_income": (
        "income",
        ("Operating Income", "Total Operating Income As Reported"),
        False,
    ),
    "rd_expense": ("income", ("Research And Development", "Research Development"), False),
    "operating_cash_flow": (
        "cashflow",
        ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"),
        False,
    ),
    "capital_expenditure": (
        "cashflow",
        ("Capital Expenditure", "Capital Expenditure Reported"),
        False,
    ),
    "depreciation_amortization": (
        "cashflow",
        (
            "Depreciation And Amortization",
            "Depreciation Amortization Depletion",
            "Reconciled Depreciation",
        ),
        False,
    ),
    "dividends_paid": (
        "cashflow",
        ("Cash Dividends Paid", "Common Stock Dividend Paid"),
        True,
    ),
    "share_repurchases": (
        "cashflow",
        ("Repurchase Of Capital Stock", "Common Stock Payments"),
        True,
    ),
    "fcf_reported": ("cashflow", ("Free Cash Flow",), False),
}


def _parse_ts(col: object) -> datetime | None:
    if isinstance(col, pd.Timestamp):
        return col.to_pydatetime().replace(tzinfo=None)
    if isinstance(col, datetime):
        return col.replace(tzinfo=None)
    try:
        return pd.Timestamp(str(col)).to_pydatetime().replace(tzinfo=None)
    except Exception:
        return None


def _sorted_dated_cols(df: pd.DataFrame | None) -> list[tuple[datetime, object]]:
    if df is None or df.empty:
        return []
    pairs: list[tuple[datetime, object]] = []
    for col in df.columns:
        dt = _parse_ts(col)
        if dt is not None:
            pairs.append((dt, col))
    pairs.sort(key=lambda item: item[0], reverse=True)
    return pairs


def _find_matching_row(df: pd.DataFrame, aliases: tuple[str, ...]) -> object | None:
    lower_map = {str(idx).strip().lower(): idx for idx in df.index}
    for alias in aliases:
        if alias in df.index:
            return alias
        hit = lower_map.get(alias.lower())
        if hit is not None:
            return hit
    return None


def _to_finite_float(val: object) -> float | None:
    if val is None or pd.isna(val):
        return None
    try:
        f = float(val)
    except Exception:
        return None
    return f if math.isfinite(f) else None


def _row_exists_in_any(frames: list[pd.DataFrame | None], aliases: tuple[str, ...]) -> bool:
    for df in frames:
        if df is not None and not df.empty and _find_matching_row(df, aliases) is not None:
            return True
    return False


def _extract_single_field(
    *,
    field_name: str,
    kind: StatementKind,
    aliases: tuple[str, ...],
    allow_absent_zero: bool,
    ttm_df: pd.DataFrame | None,
    q_df: pd.DataFrame | None,
    a_df: pd.DataFrame | None,
    anchor_end: datetime | None,
) -> tuple[float | None, FieldProvenance]:
    # Tier 1: yf_ttm
    if ttm_df is not None and not ttm_df.empty:
        row_key = _find_matching_row(ttm_df, aliases)
        if row_key is not None:
            cols = _sorted_dated_cols(ttm_df)
            target_col = cols[0][1] if cols else ttm_df.columns[0]
            val = _to_finite_float(ttm_df.loc[row_key, target_col])
            if val is not None:
                return val, FieldProvenance(
                    source_tier="yf_ttm",
                    detail=f"TTM row {row_key!r}",
                )

    # Tier 2: yf_sum_4q (contiguous 4 quarters within 5 days of anchor_end, gaps <= 100 days)
    if q_df is not None and not q_df.empty:
        row_key = _find_matching_row(q_df, aliases)
        if row_key is not None:
            dated_cols = _sorted_dated_cols(q_df)
            if len(dated_cols) >= 4:
                window = dated_cols[:4]
                end_dt = window[0][0]
                end_ok = anchor_end is None or abs((end_dt - anchor_end).days) <= 5
                gaps_ok = all(
                    0 < (window[i][0] - window[i + 1][0]).days <= 100 for i in range(3)
                )
                if end_ok and gaps_ok:
                    vals = [_to_finite_float(q_df.loc[row_key, c]) for _, c in window]
                    if all(v is not None for v in vals):
                        total = float(sum(v for v in vals if v is not None))
                        return total, FieldProvenance(
                            source_tier="yf_sum_4q",
                            detail=f"4Q sum of {row_key!r} ending {end_dt.strftime('%Y-%m-%d')}",
                        )

    # Tier 3: row_absent_zero strictly for dividends_paid / share_repurchases absent everywhere
    if allow_absent_zero and not _row_exists_in_any([ttm_df, q_df, a_df], aliases):
        return 0.0, FieldProvenance(
            source_tier="row_absent_zero",
            detail=f"{field_name} row absent across TTM, quarterly, and annual statements; treated as $0.",
        )

    # Tier 4: missing (never coerce core metrics or partial rows to 0)
    return None, FieldProvenance(
        source_tier="missing",
        detail=f"{field_name} unavailable or incomplete across TTM and contiguous 4Q window.",
    )


def extract_financials(source: StatementSource) -> ExtractedFinancials:
    """Extract USD TTM financial fields using the 4-tier missing-data policy."""
    currency = source.financial_currency()
    if currency is not None and currency != "USD":
        raise IngestionDataError(
            f"Unsupported reporting currency {currency!r}; single-currency USD required."
        )

    ttm_inc = source.ttm("income")
    ttm_cf = source.ttm("cashflow")
    q_inc = source.quarterly("income")
    q_cf = source.quarterly("cashflow")
    a_inc = source.annual("income")
    a_cf = source.annual("cashflow")

    anchor_dates: list[datetime] = []
    for df in (ttm_inc, ttm_cf):
        cols = _sorted_dated_cols(df)
        if cols:
            anchor_dates.append(cols[0][0])
    if not anchor_dates:
        for df in (q_inc, q_cf):
            cols = _sorted_dated_cols(df)
            if cols:
                anchor_dates.append(cols[0][0])

    if not anchor_dates:
        raise IngestionDataError("No dated TTM or quarterly financial statements returned.")

    anchor_end = max(anchor_dates)
    fiscal_period_end = anchor_end.strftime("%Y-%m-%d")

    values: dict[str, float | None] = {}
    provenance: dict[str, FieldProvenance] = {}

    for field_name, (kind, aliases, allow_absent_zero) in _FIELD_SPECS.items():
        ttm_df = ttm_inc if kind == "income" else ttm_cf
        q_df = q_inc if kind == "income" else q_cf
        a_df = a_inc if kind == "income" else a_cf
        val, prov = _extract_single_field(
            field_name=field_name,
            kind=kind,
            aliases=aliases,
            allow_absent_zero=allow_absent_zero,
            ttm_df=ttm_df,
            q_df=q_df,
            a_df=a_df,
            anchor_end=anchor_end,
        )
        if field_name in {"capital_expenditure", "depreciation_amortization", "rd_expense", "dividends_paid", "share_repurchases"} and val is not None:
            val = normalize_outflow(val)
        values[field_name] = val
        provenance[field_name] = prov

    fields = FinancialFields(
        revenue=values["revenue"],
        net_income=values["net_income"],
        operating_income=values["operating_income"],
        operating_cash_flow=values["operating_cash_flow"],
        capital_expenditure=values["capital_expenditure"],
        depreciation_amortization=values["depreciation_amortization"],
        rd_expense=values["rd_expense"],
        dividends_paid=values["dividends_paid"],
        share_repurchases=values["share_repurchases"],
        fcf_reported=values["fcf_reported"],
        currency="USD",
        fiscal_period_end=fiscal_period_end,
        data_source="yfinance",
        provenance=provenance,
    )
    return ExtractedFinancials(fields=fields)
