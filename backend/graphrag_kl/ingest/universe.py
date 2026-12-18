"""Live Wikipedia S&P 500 constituent fetch and AI universe intersection."""

from __future__ import annotations

import io
import re

import httpx
import pandas as pd

from graphrag_kl.domain.models import ExclusionRecord, SP500Constituent
from graphrag_kl.errors import UniverseFetchError
from graphrag_kl.ingest.taxonomy_loader import TaxonomyBundle, TaxonomyCompanyEntry

WIKIPEDIA_SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
DEFAULT_USER_AGENT = "graphrag-kl/0.3.0 (research-graphrag-local; zero-api-key)"
MIN_SP500_ROWS = 490


def normalize_ticker(raw: str) -> str:
    """Normalize ticker symbols to Yahoo Finance format (e.g. BRK.B -> BRK-B)."""
    return re.sub(r"\s+", "", raw.strip().upper()).replace(".", "-")


def parse_sp500_html(html: str) -> list[SP500Constituent]:
    """Parse Wikipedia's `table#constituents` into normalized SP500Constituent records."""
    if not html or not html.strip():
        raise UniverseFetchError("Wikipedia S&P 500 HTML response was empty.")
    try:
        tables = pd.read_html(io.StringIO(html), attrs={"id": "constituents"})
    except Exception as exc:
        raise UniverseFetchError(f"Failed to parse Wikipedia table#constituents: {exc}") from exc

    if not tables:
        raise UniverseFetchError("Wikipedia HTML did not contain table#constituents.")

    df = tables[0]
    col_map = {str(c).strip().lower(): c for c in df.columns}
    sym_col = col_map.get("symbol")
    name_col = col_map.get("security")
    sector_col = col_map.get("gics sector")
    sub_col = col_map.get("gics sub-industry")
    cik_col = col_map.get("cik")

    if sym_col is None or name_col is None or sector_col is None or sub_col is None:
        raise UniverseFetchError(
            f"Unexpected columns in Wikipedia table#constituents: {list(df.columns)}"
        )

    constituents: list[SP500Constituent] = []
    seen: set[str] = set()
    for _, row in df.iterrows():
        raw_sym = str(row[sym_col]).strip()
        if not raw_sym or raw_sym.lower() == "nan":
            continue
        ticker = normalize_ticker(raw_sym)
        if ticker in seen:
            continue
        seen.add(ticker)

        cik_val: str | None = None
        if cik_col is not None and pd.notna(row[cik_col]):
            raw_cik = str(row[cik_col]).strip()
            if raw_cik.endswith(".0"):
                raw_cik = raw_cik[:-2]
            if raw_cik.isdigit():
                cik_val = raw_cik.zfill(10)

        constituents.append(
            SP500Constituent(
                ticker=ticker,
                name=str(row[name_col]).strip(),
                gics_sector=str(row[sector_col]).strip(),
                gics_sub_industry=str(row[sub_col]).strip(),
                cik=cik_val,
            )
        )

    if len(constituents) < MIN_SP500_ROWS:
        raise UniverseFetchError(
            f"Parsed only {len(constituents)} S&P 500 constituents (minimum expected {MIN_SP500_ROWS})."
        )
    return constituents


def fetch_sp500_constituents(timeout_s: float = 15.0) -> list[SP500Constituent]:
    """Fetch live S&P 500 constituents from Wikipedia."""
    try:
        resp = httpx.get(
            WIKIPEDIA_SP500_URL,
            headers={"User-Agent": DEFAULT_USER_AGENT},
            timeout=timeout_s,
            follow_redirects=True,
        )
        resp.raise_for_status()
    except Exception as exc:
        raise UniverseFetchError(f"HTTP error fetching Wikipedia S&P 500 table: {exc}") from exc
    return parse_sp500_html(resp.text)


def resolve_ai_universe(
    taxonomy: TaxonomyBundle,
    constituents: list[SP500Constituent],
) -> tuple[list[tuple[TaxonomyCompanyEntry, SP500Constituent]], list[ExclusionRecord]]:
    """Intersect curated AI taxonomy against live S&P 500 constituents."""
    by_ticker = {c.ticker: c for c in constituents}
    resolved: list[tuple[TaxonomyCompanyEntry, SP500Constituent]] = []
    exclusions: list[ExclusionRecord] = []

    for ticker, entry in sorted(taxonomy.companies.items()):
        member = by_ticker.get(ticker)
        if member is None:
            exclusions.append(
                ExclusionRecord(
                    ticker=ticker,
                    name=entry.aliases[0] if entry.aliases else ticker,
                    reason="Not currently present in live Wikipedia S&P 500 constituents.",
                )
            )
            continue
        resolved.append((entry, member))
    return resolved, exclusions
