"""Shared pytest fixtures for recorded financial snapshots and sample knowledge graphs."""

from __future__ import annotations

from pathlib import Path

import pytest

from graphrag_kl.domain.kalecki_levy import classify, compute_components
from graphrag_kl.domain.models import (
    ActiveSnapshot,
    CompanySnapshot,
    FieldProvenance,
    FinancialFields,
    SP500Constituent,
)
from graphrag_kl.graph.builder import GraphContext, build_graph
from graphrag_kl.ingest.taxonomy_loader import TaxonomyBundle, load_taxonomy


def make_company_snapshot(
    *,
    ticker: str,
    name: str,
    gics_sector: str,
    primary_role: str,
    revenue: float | None,
    net_income: float | None,
    operating_income: float | None,
    ocf: float | None,
    capex: float | None,
    da: float | None = 1e9,
    rd: float | None = 1e9,
    dividends: float | None = 0.0,
    buybacks: float | None = 0.0,
    fcf_reported: float | None = None,
    secondary_roles: list[str] | None = None,
) -> CompanySnapshot:
    fields = FinancialFields(
        revenue=revenue,
        net_income=net_income,
        operating_income=operating_income,
        operating_cash_flow=ocf,
        capital_expenditure=capex,
        depreciation_amortization=da,
        rd_expense=rd,
        dividends_paid=dividends,
        share_repurchases=buybacks,
        fcf_reported=fcf_reported,
        currency="USD",
        fiscal_period_end="2026-09-30",
        data_source="yfinance",
        provenance={
            "net_income": FieldProvenance(source_tier="yf_ttm", detail="TTM recorded fixture"),
            "operating_cash_flow": FieldProvenance(source_tier="yf_ttm", detail="TTM recorded fixture"),
        },
    )
    kl = compute_components(fields)
    cls = classify(kl)
    return CompanySnapshot(
        ticker=ticker,
        name=name,
        cik="0000000001",
        gics_sector=gics_sector,
        gics_sub_industry=primary_role,
        primary_role=primary_role,  # type: ignore[arg-type]
        secondary_roles=secondary_roles or [],  # type: ignore[arg-type]
        ai_rationale=f"Curated S&P 500 AI business ({primary_role}).",
        fetched_at="2026-12-18T18:00:00+00:00",
        is_stale=False,
        fields=fields,
        kl=kl,
        classification=cls,
    )


@pytest.fixture(scope="session")
def taxonomy() -> TaxonomyBundle:
    return load_taxonomy()


@pytest.fixture(scope="session")
def sample_snapshot() -> ActiveSnapshot:
    companies = [
        # INTC: GAAP unprofitable, positive FCF, missing dividends/buybacks -> KL indeterminate
        make_company_snapshot(
            ticker="INTC",
            name="Intel Corporation",
            gics_sector="Information Technology",
            primary_role="ai_semiconductors",
            revenue=53.1e9,
            net_income=-12.03e9,
            operating_income=-2.95e9,
            ocf=18.85e9,
            capex=15.08e9,
            dividends=None,
            buybacks=0.0,
            fcf_reported=3.77e9,
        ),
        # CRWD: GAAP operating loss, positive FCF & KL net saver
        make_company_snapshot(
            ticker="CRWD",
            name="CrowdStrike Holdings, Inc.",
            gics_sector="Information Technology",
            primary_role="ai_security_data",
            revenue=4.2e9,
            net_income=-0.09e9,
            operating_income=-0.053e9,
            ocf=1.45e9,
            capex=0.35e9,
            dividends=0.0,
            buybacks=0.0,
            fcf_reported=1.10e9,
        ),
        # ORCL: GAAP profitable, massive CapEx cash burner (FCF -$28.72B), Div $5.94B, BB None
        make_company_snapshot(
            ticker="ORCL",
            name="Oracle Corporation",
            gics_sector="Information Technology",
            primary_role="hyperscalers_cloud",
            revenue=64.0e9,
            net_income=18.92e9,
            operating_income=25.10e9,
            ocf=46.94e9,
            capex=75.66e9,
            dividends=5.94e9,
            buybacks=None,
            fcf_reported=-28.72e9,
        ),
        # SMCI: GAAP profitable, CapEx/working-capital cash burner (FCF -$6.50B)
        make_company_snapshot(
            ticker="SMCI",
            name="Super Micro Computer, Inc.",
            gics_sector="Information Technology",
            primary_role="ai_servers_networking",
            revenue=22.0e9,
            net_income=1.40e9,
            operating_income=1.80e9,
            ocf=-5.90e9,
            capex=0.60e9,
            dividends=0.0,
            buybacks=0.0,
            fcf_reported=-6.50e9,
        ),
        # MSFT: GAAP profitable, distribution dissaver (FCF +$65B, Div+BB $72B -> KL_Net_Balance -$7B)
        make_company_snapshot(
            ticker="MSFT",
            name="Microsoft Corporation",
            gics_sector="Information Technology",
            primary_role="hyperscalers_cloud",
            revenue=261.0e9,
            net_income=96.0e9,
            operating_income=118.0e9,
            ocf=130.0e9,
            capex=65.0e9,
            dividends=24.0e9,
            buybacks=48.0e9,
            fcf_reported=65.0e9,
        ),
        # NVDA: Profitable net saver upstream GPU supplier
        make_company_snapshot(
            ticker="NVDA",
            name="NVIDIA Corporation",
            gics_sector="Information Technology",
            primary_role="ai_semiconductors",
            revenue=148.0e9,
            net_income=78.0e9,
            operating_income=92.0e9,
            ocf=75.0e9,
            capex=4.0e9,
            dividends=1.0e9,
            buybacks=32.0e9,
            fcf_reported=71.0e9,
        ),
        # AMZN: Profitable net saver hyperscaler
        make_company_snapshot(
            ticker="AMZN",
            name="Amazon.com, Inc.",
            gics_sector="Consumer Discretionary",
            primary_role="hyperscalers_cloud",
            revenue=638.0e9,
            net_income=59.0e9,
            operating_income=68.0e9,
            ocf=115.0e9,
            capex=83.0e9,
            dividends=0.0,
            buybacks=0.0,
            fcf_reported=32.0e9,
        ),
        # CRM: Distribution dissaver
        make_company_snapshot(
            ticker="CRM",
            name="Salesforce, Inc.",
            gics_sector="Information Technology",
            primary_role="enterprise_ai_software",
            revenue=38.0e9,
            net_income=6.2e9,
            operating_income=7.8e9,
            ocf=13.1e9,
            capex=0.7e9,
            dividends=1.5e9,
            buybacks=13.65e9,
            fcf_reported=12.4e9,
        ),
    ]
    constituents = [
        SP500Constituent(
            ticker=c.ticker,
            name=c.name,
            gics_sector=c.gics_sector,
            gics_sub_industry=c.gics_sub_industry,
            cik=c.cik,
        )
        for c in companies
    ] + [
        SP500Constituent(
            ticker="AAPL",
            name="Apple Inc.",
            gics_sector="Information Technology",
            gics_sub_industry="Technology Hardware, Storage & Peripherals",
            cik="0000320193",
        ),
        SP500Constituent(
            ticker="JPM",
            name="JPMorgan Chase & Co.",
            gics_sector="Financials",
            gics_sub_industry="Diversified Banks",
            cik="0000019617",
        ),
    ]
    return ActiveSnapshot(
        run_id="run-fixture-001",
        created_at="2026-12-18T18:00:00+00:00",
        sp500_count=503,
        companies=companies,
        constituents=constituents,
    )


@pytest.fixture(scope="session")
def sample_graph(sample_snapshot: ActiveSnapshot, taxonomy: TaxonomyBundle) -> GraphContext:
    return build_graph(sample_snapshot, taxonomy)


@pytest.fixture(scope="session")
def fixtures_dir() -> Path:
    return Path(__file__).resolve().parent / "fixtures"
