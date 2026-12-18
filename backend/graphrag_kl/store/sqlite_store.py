"""SQLite WAL persistence for S&P 500 constituents, AI company snapshots, and run history."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from graphrag_kl.domain.models import (
    ActiveSnapshot,
    CompanySnapshot,
    ExclusionRecord,
    IngestionFailure,
    IngestionResult,
    SP500Constituent,
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS app_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT PRIMARY KEY,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    sp500_count INTEGER NOT NULL,
    resolved_count INTEGER NOT NULL,
    fetched_count INTEGER NOT NULL,
    stale_count INTEGER NOT NULL,
    failed_count INTEGER NOT NULL,
    exclusions_json TEXT NOT NULL,
    failures_json TEXT NOT NULL,
    error_message TEXT
);

CREATE TABLE IF NOT EXISTS sp500_constituents (
    run_id TEXT NOT NULL,
    ticker TEXT NOT NULL,
    name TEXT NOT NULL,
    gics_sector TEXT NOT NULL,
    gics_sub_industry TEXT NOT NULL,
    cik TEXT,
    PRIMARY KEY (run_id, ticker)
);

CREATE TABLE IF NOT EXISTS company_snapshots (
    run_id TEXT NOT NULL,
    ticker TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    PRIMARY KEY (run_id, ticker)
);
"""


class SqliteStore:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn: sqlite3.Connection | None = None

    def open(self) -> None:
        with self._lock:
            if self._conn is not None:
                return
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(self.db_path), check_same_thread=False, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA busy_timeout=5000;")
            conn.executescript(_SCHEMA_SQL)
            self._conn = conn

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None

    def _require_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            self.open()
        assert self._conn is not None
        return self._conn

    def get_active_run_id(self) -> str | None:
        with self._lock:
            conn = self._require_conn()
            row = conn.execute(
                "SELECT value FROM app_meta WHERE key = 'active_run_id'"
            ).fetchone()
            return str(row["value"]) if row is not None else None

    def commit_run(
        self,
        *,
        run_id: str,
        created_at: str,
        constituents: list[SP500Constituent],
        companies: list[CompanySnapshot],
        exclusions: list[ExclusionRecord],
        failures: list[IngestionFailure],
        resolved_count: int,
        fetched_count: int,
        stale_count: int,
        failed_count: int,
    ) -> IngestionResult:
        with self._lock:
            conn = self._require_conn()
            conn.execute("BEGIN IMMEDIATE;")
            try:
                conn.execute(
                    """
                    INSERT INTO ingestion_runs (
                        run_id, status, created_at, sp500_count, resolved_count,
                        fetched_count, stale_count, failed_count, exclusions_json, failures_json, error_message
                    ) VALUES (?, 'completed', ?, ?, ?, ?, ?, ?, ?, ?, NULL)
                    """,
                    (
                        run_id,
                        created_at,
                        len(constituents),
                        resolved_count,
                        fetched_count,
                        stale_count,
                        failed_count,
                        json.dumps([e.model_dump() for e in exclusions]),
                        json.dumps([f.model_dump() for f in failures]),
                    ),
                )
                conn.executemany(
                    """
                    INSERT INTO sp500_constituents (run_id, ticker, name, gics_sector, gics_sub_industry, cik)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (run_id, c.ticker, c.name, c.gics_sector, c.gics_sub_industry, c.cik)
                        for c in constituents
                    ],
                )
                conn.executemany(
                    """
                    INSERT INTO company_snapshots (run_id, ticker, payload_json)
                    VALUES (?, ?, ?)
                    """,
                    [(run_id, comp.ticker, comp.model_dump_json()) for comp in companies],
                )
                conn.execute(
                    """
                    INSERT INTO app_meta (key, value) VALUES ('active_run_id', ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value
                    """,
                    (run_id,),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise

        return IngestionResult(
            run_id=run_id,
            created_at=created_at,
            sp500_count=len(constituents),
            resolved_count=resolved_count,
            fetched_count=fetched_count,
            stale_count=stale_count,
            failed_count=failed_count,
            failures=failures,
            exclusions=exclusions,
        )

    def record_failed_run(
        self,
        *,
        run_id: str,
        created_at: str,
        sp500_count: int,
        resolved_count: int,
        fetched_count: int,
        stale_count: int,
        failed_count: int,
        exclusions: list[ExclusionRecord],
        failures: list[IngestionFailure],
        error_message: str,
    ) -> None:
        with self._lock:
            conn = self._require_conn()
            conn.execute("BEGIN IMMEDIATE;")
            try:
                conn.execute(
                    """
                    INSERT INTO ingestion_runs (
                        run_id, status, created_at, sp500_count, resolved_count,
                        fetched_count, stale_count, failed_count, exclusions_json, failures_json, error_message
                    ) VALUES (?, 'failed', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        created_at,
                        sp500_count,
                        resolved_count,
                        fetched_count,
                        stale_count,
                        failed_count,
                        json.dumps([e.model_dump() for e in exclusions]),
                        json.dumps([f.model_dump() for f in failures]),
                        error_message,
                    ),
                )
                conn.execute("COMMIT;")
            except Exception:
                conn.execute("ROLLBACK;")
                raise

    def load_active_snapshot(self) -> ActiveSnapshot | None:
        with self._lock:
            conn = self._require_conn()
            run_id = self.get_active_run_id()
            if not run_id:
                return None
            run_row = conn.execute(
                "SELECT * FROM ingestion_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if run_row is None:
                return None

            comp_rows = conn.execute(
                "SELECT payload_json FROM company_snapshots WHERE run_id = ? ORDER BY ticker",
                (run_id,),
            ).fetchall()
            const_rows = conn.execute(
                """
                SELECT ticker, name, gics_sector, gics_sub_industry, cik
                FROM sp500_constituents
                WHERE run_id = ?
                ORDER BY ticker
                """,
                (run_id,),
            ).fetchall()

            companies = [CompanySnapshot.model_validate_json(r["payload_json"]) for r in comp_rows]
            constituents = [
                SP500Constituent(
                    ticker=r["ticker"],
                    name=r["name"],
                    gics_sector=r["gics_sector"],
                    gics_sub_industry=r["gics_sub_industry"],
                    cik=r["cik"],
                )
                for r in const_rows
            ]
            exclusions = [
                ExclusionRecord.model_validate(item)
                for item in json.loads(run_row["exclusions_json"])
            ]
            failures = [
                IngestionFailure.model_validate(item)
                for item in json.loads(run_row["failures_json"])
            ]
            return ActiveSnapshot(
                run_id=run_id,
                created_at=str(run_row["created_at"]),
                sp500_count=int(run_row["sp500_count"]),
                companies=companies,
                constituents=constituents,
                exclusions=exclusions,
                failures=failures,
            )
