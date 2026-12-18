"""Parallel live ingestion pipeline with retries, stale carry-forward, and abort guard."""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Callable
from uuid import uuid4

from graphrag_kl.domain.kalecki_levy import classify, compute_components
from graphrag_kl.domain.models import (
    CompanySnapshot,
    IngestionFailure,
    IngestionResult,
    SP500Constituent,
)
from graphrag_kl.errors import IngestionDataError
from graphrag_kl.ingest.financials import StatementSource, YFinanceSource, extract_financials
from graphrag_kl.ingest.taxonomy_loader import TaxonomyBundle, TaxonomyCompanyEntry
from graphrag_kl.ingest.universe import fetch_sp500_constituents, resolve_ai_universe
from graphrag_kl.store.sqlite_store import SqliteStore
from graphrag_kl.telemetry import get_logger, log_event

logger = get_logger("graphrag_kl.ingest")


def _extract_with_retries(
    ticker: str,
    source_factory: Callable[[str], StatementSource],
    retry_delays: tuple[float, ...],
    cancel_event: threading.Event | None,
) -> CompanySnapshot | tuple[str, Exception]:
    raise NotImplementedError


def run_ingestion(
    store: SqliteStore,
    taxonomy: TaxonomyBundle,
    *,
    constituents_fetcher: Callable[[], list[SP500Constituent]] = fetch_sp500_constituents,
    source_factory: Callable[[str], StatementSource] = YFinanceSource,
    cancel_event: threading.Event | None = None,
    progress_cb: Callable[[int, int, str | None], None] | None = None,
    max_workers: int = 4,
    per_ticker_timeout_s: float = 20.0,
    retry_delays: tuple[float, ...] = (1.0, 3.0),
    max_failure_ratio: float = 0.20,
) -> IngestionResult:
    """Execute end-to-end live S&P 500 AI ingestion and atomic SQLite commit."""
    store.open()
    run_id = f"run-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
    created_at = datetime.now(timezone.utc).isoformat()

    if cancel_event and cancel_event.is_set():
        raise IngestionDataError("Ingestion cancelled before fetching constituents.")

    constituents = constituents_fetcher()
    resolved, exclusions = resolve_ai_universe(taxonomy, constituents)
    resolved_count = len(resolved)

    prior_snapshot = store.load_active_snapshot()
    prior_by_ticker = {c.ticker: c for c in prior_snapshot.companies} if prior_snapshot else {}

    if progress_cb:
        progress_cb(0, resolved_count, None)

    def _worker(entry: TaxonomyCompanyEntry, member: SP500Constituent) -> CompanySnapshot:
        last_exc: Exception | None = None
        attempts = len(retry_delays) + 1
        for attempt in range(attempts):
            if cancel_event and cancel_event.is_set():
                raise IngestionDataError(f"Ingestion cancelled during {entry.ticker}.")
            try:
                source = source_factory(entry.ticker)
                extracted = extract_financials(source)
                kl = compute_components(extracted.fields)
                classification = classify(kl)
                return CompanySnapshot(
                    ticker=entry.ticker,
                    name=member.name,
                    cik=member.cik,
                    gics_sector=member.gics_sector,
                    gics_sub_industry=member.gics_sub_industry,
                    primary_role=entry.primary_role,
                    secondary_roles=list(entry.secondary_roles),
                    ai_rationale=entry.rationale,
                    fetched_at=datetime.now(timezone.utc).isoformat(),
                    is_stale=False,
                    fields=extracted.fields,
                    kl=kl,
                    classification=classification,
                )
            except Exception as exc:
                last_exc = exc
                if attempt < len(retry_delays):
                    time.sleep(retry_delays[attempt])
        assert last_exc is not None
        raise last_exc

    companies_by_ticker: dict[str, CompanySnapshot] = {}
    failures: list[IngestionFailure] = []
    fetched_count = 0
    stale_count = 0
    failed_count = 0
    completed = 0

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(_worker, entry, member): (entry, member)
            for entry, member in resolved
        }
        for fut in as_completed(future_map):
            entry, _member = future_map[fut]
            completed += 1
            try:
                snap = fut.result(timeout=per_ticker_timeout_s)
                companies_by_ticker[entry.ticker] = snap
                fetched_count += 1
            except Exception as exc:
                failed_count += 1
                prior = prior_by_ticker.get(entry.ticker)
                if prior is not None:
                    companies_by_ticker[entry.ticker] = prior.model_copy(update={"is_stale": True})
                    stale_count += 1
                    failures.append(
                        IngestionFailure(
                            ticker=entry.ticker,
                            error=str(exc),
                            carried_forward=True,
                        )
                    )
                else:
                    failures.append(
                        IngestionFailure(
                            ticker=entry.ticker,
                            error=str(exc),
                            carried_forward=False,
                        )
                    )
            if progress_cb:
                progress_cb(completed, resolved_count, entry.ticker)

    failure_ratio = (failed_count / resolved_count) if resolved_count > 0 else 1.0
    if resolved_count == 0 or failure_ratio > max_failure_ratio:
        msg = (
            f"Ingestion aborted: {failed_count}/{resolved_count} tickers failed "
            f"({failure_ratio:.1%} > {max_failure_ratio:.0%} limit)."
        )
        store.record_failed_run(
            run_id=run_id,
            created_at=created_at,
            sp500_count=len(constituents),
            resolved_count=resolved_count,
            fetched_count=fetched_count,
            stale_count=stale_count,
            failed_count=failed_count,
            exclusions=exclusions,
            failures=failures,
            error_message=msg,
        )
        log_event(logger, 40, "ingestion_aborted", run_id=run_id, failed=failed_count, total=resolved_count)
        raise IngestionDataError(msg, details={"failures": [f.model_dump() for f in failures]})

    ordered_companies = [companies_by_ticker[t] for t in sorted(companies_by_ticker)]
    result = store.commit_run(
        run_id=run_id,
        created_at=created_at,
        constituents=constituents,
        companies=ordered_companies,
        exclusions=exclusions,
        failures=failures,
        resolved_count=resolved_count,
        fetched_count=fetched_count,
        stale_count=stale_count,
        failed_count=failed_count,
    )
    log_event(
        logger,
        20,
        "ingestion_committed",
        run_id=run_id,
        fetched=fetched_count,
        stale=stale_count,
        failed=failed_count,
    )
    return result
