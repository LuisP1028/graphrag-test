"""Unit tests for taxonomy validation, Wikipedia parsing, 4-tier extraction, and ingestion abort guards."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from graphrag_kl.domain.models import SP500Constituent
from graphrag_kl.errors import IngestionDataError, TaxonomyError, UniverseFetchError
from graphrag_kl.ingest.financials import RecordedFrameSource, extract_financials
from graphrag_kl.ingest.pipeline import run_ingestion
from graphrag_kl.ingest.taxonomy_loader import load_taxonomy, validate_taxonomy
from graphrag_kl.ingest.universe import normalize_ticker, parse_sp500_html, resolve_ai_universe
from graphrag_kl.store.sqlite_store import SqliteStore


def test_taxonomy_loads_cleanly() -> None:
    bundle = load_taxonomy()
    assert len(bundle.roles) == 5
    assert len(bundle.companies) >= 40
    assert "NVDA" in bundle.companies
    assert "ORCL" in bundle.companies


def test_taxonomy_rejects_self_loop() -> None:
    bundle = load_taxonomy()
    raw_u = {
        "roles": [r.model_dump() for r in bundle.roles.values()],
        "companies": [
            {
                "ticker": "NVDA",
                "primary_role": "ai_semiconductors",
                "secondary_roles": [],
                "aliases": ["Nvidia"],
                "rationale": "GPU supplier",
            }
        ],
    }
    raw_l = {
        "supplies_or_depends_on": [
            {
                "source": "NVDA",
                "target": "NVDA",
                "rationale": "Self loop",
                "source_url": "https://example.com",
            }
        ],
        "ai_ecosystem_links": [],
    }
    with pytest.raises(TaxonomyError):
        validate_taxonomy(raw_u, raw_l)


def test_wikipedia_parser_and_normalize() -> None:
    assert normalize_ticker("BRK.B") == "BRK-B"
    rows = "".join(
        f"<tr><td>T{i:03d}</td><td>Company {i}</td><td>Information Technology</td><td>Semiconductors</td><td>00000{i:05d}</td></tr>"
        for i in range(500)
    )
    html = (
        "<table id='constituents'><thead><tr>"
        "<th>Symbol</th><th>Security</th><th>GICS Sector</th><th>GICS Sub-Industry</th><th>CIK</th>"
        "</tr></thead><tbody>" + rows + "</tbody></table>"
    )
    parsed = parse_sp500_html(html)
    assert len(parsed) == 500
    assert parsed[0].cik == "0000000000"

    with pytest.raises(UniverseFetchError):
        parse_sp500_html("<html><body><p>no table</p></body></html>")


def test_4_tier_financial_extraction_and_currency_guard() -> None:
    q_cols = pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31"])
    ttm_inc = pd.DataFrame(
        {"2026-09-30": [50e9, -5e9, -1e9]},
        index=["Total Revenue", "Net Income", "Operating Income"],
    )
    ttm_inc.columns = pd.to_datetime(ttm_inc.columns)

    ttm_cf = pd.DataFrame(
        {"2026-09-30": [10e9, -8e9]},
        index=["Operating Cash Flow", "Capital Expenditure"],
    )
    ttm_cf.columns = pd.to_datetime(ttm_cf.columns)

    # Buybacks present only in quarterly -> 4Q sum tier
    q_cf = pd.DataFrame(
        {q_cols[0]: [-1e9], q_cols[1]: [-1e9], q_cols[2]: [-1e9], q_cols[3]: [-1e9]},
        index=["Repurchase Of Capital Stock"],
    )
    # Dividends absent everywhere -> row_absent_zero
    src = RecordedFrameSource(ttm_income=ttm_inc, ttm_cashflow=ttm_cf, quarterly_cashflow=q_cf, currency="USD")
    ext = extract_financials(src)
    assert ext.fields.net_income == -5e9
    assert ext.fields.capital_expenditure == 8e9
    assert ext.fields.share_repurchases == 4e9
    assert ext.fields.provenance["share_repurchases"].source_tier == "yf_sum_4q"
    assert ext.fields.dividends_paid == 0.0
    assert ext.fields.provenance["dividends_paid"].source_tier == "row_absent_zero"

    bad_cur = RecordedFrameSource(ttm_income=ttm_inc, ttm_cashflow=ttm_cf, currency="EUR")
    with pytest.raises(IngestionDataError):
        extract_financials(bad_cur)


def test_pipeline_stale_carry_forward_and_abort_guard(tmp_path: Path) -> None:
    bundle = load_taxonomy()
    # Build small synthetic constituent list matching 5 AI companies
    tickers = ["INTC", "ORCL", "NVDA", "SMCI", "CRWD"]
    constituents = [
        SP500Constituent(
            ticker=t,
            name=f"{t} Inc",
            gics_sector="Information Technology",
            gics_sub_industry="AI",
            cik="0000000001",
        )
        for t in tickers
    ]

    # Reduce taxonomy to 5 tickers for deterministic fast test
    small_bundle = validate_taxonomy(
        {
            "roles": [r.model_dump() for r in bundle.roles.values()],
            "companies": [
                {
                    "ticker": t,
                    "primary_role": bundle.companies[t].primary_role,
                    "secondary_roles": [],
                    "aliases": list(bundle.companies[t].aliases),
                    "rationale": bundle.companies[t].rationale,
                }
                for t in tickers
            ],
        },
        {"supplies_or_depends_on": [], "ai_ecosystem_links": []},
    )

    def _good_source(_ticker: str) -> RecordedFrameSource:
        ttm_inc = pd.DataFrame(
            {pd.Timestamp("2026-09-30"): [20e9, 2e9, 3e9]},
            index=["Total Revenue", "Net Income", "Operating Income"],
        )
        ttm_cf = pd.DataFrame(
            {pd.Timestamp("2026-09-30"): [5e9, -2e9]},
            index=["Operating Cash Flow", "Capital Expenditure"],
        )
        return RecordedFrameSource(ttm_income=ttm_inc, ttm_cashflow=ttm_cf, currency="USD")

    store = SqliteStore(tmp_path / "test.sqlite")
    res1 = run_ingestion(
        store,
        small_bundle,
        constituents_fetcher=lambda: constituents,
        source_factory=_good_source,
        retry_delays=(),
    )
    assert res1.fetched_count == 5

    # Run 2: 1/5 (20%) fails -> allowed, carried forward as stale
    def _one_fail_source(ticker: str) -> RecordedFrameSource:
        if ticker == "CRWD":
            raise RuntimeError("transient error")
        return _good_source(ticker)

    res2 = run_ingestion(
        store,
        small_bundle,
        constituents_fetcher=lambda: constituents,
        source_factory=_one_fail_source,
        retry_delays=(),
    )
    assert res2.stale_count == 1
    snap2 = store.load_active_snapshot()
    assert snap2 is not None
    crwd = [c for c in snap2.companies if c.ticker == "CRWD"][0]
    assert crwd.is_stale is True

    # Run 3: 2/5 (40% > 20%) fails -> aborts without overwriting active_run_id
    def _two_fail_source(ticker: str) -> RecordedFrameSource:
        if ticker in {"CRWD", "SMCI"}:
            raise RuntimeError("widespread outage")
        return _good_source(ticker)

    with pytest.raises(IngestionDataError):
        run_ingestion(
            store,
            small_bundle,
            constituents_fetcher=lambda: constituents,
            source_factory=_two_fail_source,
            retry_delays=(),
        )
    assert store.get_active_run_id() == res2.run_id
    store.close()
