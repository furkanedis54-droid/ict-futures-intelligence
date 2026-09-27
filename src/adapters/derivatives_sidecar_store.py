"""Append-only SQLite storage for the isolated derivatives sidecar."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
from typing import Any
import zlib

from adapters.binance_derivatives_sidecar import PublicPayload
from data.derivative_observations import (
    FundingSettlement,
    InstrumentSnapshot,
    OpenInterest5m,
    PerpetualKline5m,
    PremiumSnapshot,
)


SCHEMA_VERSION = 2
REQUIRED_TABLES = (
    "raw_payloads",
    "raw_payload_receipts",
    "perpetual_klines_5m",
    "open_interest_5m",
    "premium_snapshots",
    "funding_settlements",
    "instrument_snapshots",
    "collection_gap_events",
    "collection_runs",
)


def _text(value: object) -> object:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bool):
        return int(value)
    return value


def fact_fingerprint(payload: dict[str, object]) -> str:
    """Return the semantic identity hash used by immutable sidecar facts."""
    provenance_fields = {"received_at", "available_at", "raw_sha256", "quality"}
    canonical = {
        key: _text(value)
        for key, value in payload.items()
        if key not in provenance_fields
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class DerivativesSidecarStore:
    BUSY_TIMEOUT_MILLISECONDS = 30_000

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(
            self.path,
            timeout=self.BUSY_TIMEOUT_MILLISECONDS / 1000,
        )
        self.connection.row_factory = sqlite3.Row
        self.connection.execute(f"PRAGMA busy_timeout={self.BUSY_TIMEOUT_MILLISECONDS}")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self._initialize()

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "DerivativesSidecarStore":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _initialize(self) -> None:
        self.connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS raw_payloads (
                sha256 TEXT PRIMARY KEY,
                body_encoding TEXT NOT NULL,
                body BLOB NOT NULL
            );
            CREATE TABLE IF NOT EXISTS raw_payload_receipts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sha256 TEXT NOT NULL REFERENCES raw_payloads(sha256),
                family TEXT NOT NULL,
                path TEXT NOT NULL,
                query TEXT NOT NULL,
                requested_at TEXT NOT NULL,
                received_at TEXT NOT NULL,
                content_type TEXT NOT NULL,
                UNIQUE(sha256, family, path, query, received_at)
            );
            CREATE TABLE IF NOT EXISTS perpetual_klines_5m (
                symbol TEXT NOT NULL,
                event_at TEXT NOT NULL,
                available_at TEXT NOT NULL,
                received_at TEXT NOT NULL,
                open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL,
                base_volume TEXT NOT NULL, quote_volume TEXT NOT NULL,
                trade_count INTEGER NOT NULL,
                taker_buy_base TEXT NOT NULL, taker_buy_quote TEXT NOT NULL,
                quality TEXT NOT NULL CHECK(quality IN ('LIVE','RECOVERED')),
                raw_sha256 TEXT NOT NULL REFERENCES raw_payloads(sha256),
                fact_sha256 TEXT NOT NULL,
                PRIMARY KEY(symbol, event_at)
            );
            CREATE TABLE IF NOT EXISTS open_interest_5m (
                symbol TEXT NOT NULL,
                event_at TEXT NOT NULL,
                available_at TEXT NOT NULL,
                received_at TEXT NOT NULL,
                contracts TEXT NOT NULL,
                quote_value TEXT NOT NULL,
                quality TEXT NOT NULL CHECK(quality IN ('LIVE','RECOVERED')),
                raw_sha256 TEXT NOT NULL REFERENCES raw_payloads(sha256),
                fact_sha256 TEXT NOT NULL,
                PRIMARY KEY(symbol, event_at)
            );
            CREATE TABLE IF NOT EXISTS premium_snapshots (
                symbol TEXT NOT NULL,
                event_at TEXT NOT NULL,
                available_at TEXT NOT NULL,
                received_at TEXT NOT NULL,
                mark_price TEXT NOT NULL, index_price TEXT NOT NULL, basis TEXT NOT NULL,
                indicative_funding_rate TEXT NOT NULL, interest_rate TEXT NOT NULL,
                next_funding_at TEXT NOT NULL,
                quality TEXT NOT NULL CHECK(quality IN ('LIVE','RECOVERED')),
                raw_sha256 TEXT NOT NULL REFERENCES raw_payloads(sha256),
                fact_sha256 TEXT NOT NULL,
                PRIMARY KEY(symbol, event_at)
            );
            CREATE TABLE IF NOT EXISTS funding_settlements (
                symbol TEXT NOT NULL,
                event_at TEXT NOT NULL,
                available_at TEXT NOT NULL,
                received_at TEXT NOT NULL,
                funding_rate TEXT NOT NULL,
                mark_price TEXT,
                quality TEXT NOT NULL CHECK(quality IN ('LIVE','RECOVERED')),
                raw_sha256 TEXT NOT NULL REFERENCES raw_payloads(sha256),
                fact_sha256 TEXT NOT NULL,
                PRIMARY KEY(symbol, event_at)
            );
            CREATE TABLE IF NOT EXISTS instrument_snapshots (
                symbol TEXT NOT NULL,
                snapshot_at TEXT NOT NULL,
                available_at TEXT NOT NULL,
                received_at TEXT NOT NULL,
                status TEXT NOT NULL,
                eligible INTEGER NOT NULL CHECK(eligible IN (0,1)),
                onboard_at TEXT, delivery_at TEXT,
                tick_size TEXT, quantity_step TEXT, minimum_notional TEXT,
                raw_sha256 TEXT NOT NULL REFERENCES raw_payloads(sha256),
                fact_sha256 TEXT NOT NULL,
                PRIMARY KEY(symbol, snapshot_at)
            );
            CREATE TABLE IF NOT EXISTS collection_gap_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                family TEXT NOT NULL,
                symbol TEXT NOT NULL,
                expected_event_at TEXT NOT NULL,
                event_type TEXT NOT NULL CHECK(event_type IN ('DETECTED','RECOVERED')),
                occurred_at TEXT NOT NULL,
                reason_code TEXT NOT NULL,
                UNIQUE(family, symbol, expected_event_at, event_type)
            );
            CREATE TABLE IF NOT EXISTS collection_runs (
                run_id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                completed_at TEXT,
                status TEXT NOT NULL,
                target_event_at TEXT,
                details_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_kline_event ON perpetual_klines_5m(event_at);
            CREATE INDEX IF NOT EXISTS idx_oi_event ON open_interest_5m(event_at);
            CREATE INDEX IF NOT EXISTS idx_premium_event ON premium_snapshots(event_at);
            CREATE INDEX IF NOT EXISTS idx_funding_event ON funding_settlements(event_at);
            CREATE INDEX IF NOT EXISTS idx_gap_lookup
                ON collection_gap_events(family, symbol, expected_event_at, event_type);
            """
        )
        current_version = int(self.connection.execute("PRAGMA user_version").fetchone()[0])
        if current_version < SCHEMA_VERSION:
            self._rebuild_fact_fingerprints()
            self.connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        self.connection.commit()

    def _rebuild_fact_fingerprints(self) -> None:
        fact_tables = (
            "perpetual_klines_5m",
            "open_interest_5m",
            "premium_snapshots",
            "funding_settlements",
            "instrument_snapshots",
        )
        for table in fact_tables:
            rows = self.connection.execute(
                f'SELECT rowid, * FROM "{table}"'
            ).fetchall()
            for row in rows:
                payload = {
                    key: row[key]
                    for key in row.keys()
                    if key not in {"rowid", "fact_sha256"}
                }
                self.connection.execute(
                    f'UPDATE "{table}" SET fact_sha256=? WHERE rowid=?',
                    (fact_fingerprint(payload), row["rowid"]),
                )

    def store_raw(self, family: str, payload: PublicPayload) -> None:
        self.connection.execute(
            """INSERT OR IGNORE INTO raw_payloads
               (sha256,body_encoding,body) VALUES (?,'ZLIB',?)""",
            (payload.sha256, zlib.compress(payload.body, level=6)),
        )
        self.connection.execute(
            """INSERT OR IGNORE INTO raw_payload_receipts
               (sha256,family,path,query,requested_at,received_at,content_type)
               VALUES (?,?,?,?,?,?,?)""",
            (
                payload.sha256, family, payload.path, payload.query,
                payload.requested_at.isoformat(), payload.received_at.isoformat(),
                payload.content_type,
            ),
        )

    def latest_instrument_eligibility(
        self, *, snapshot_at: datetime, cohort: tuple[str, ...]
    ) -> tuple[str, ...] | None:
        rows = self.connection.execute(
            """SELECT symbol, eligible FROM instrument_snapshots
               WHERE snapshot_at=? ORDER BY symbol""",
            (snapshot_at.isoformat(),),
        ).fetchall()
        if len(rows) != len(cohort) or {row["symbol"] for row in rows} != set(cohort):
            return None
        return tuple(symbol for symbol in cohort if next(
            row["eligible"] for row in rows if row["symbol"] == symbol
        ))

    def _insert_immutable(
        self,
        table: str,
        key_columns: tuple[str, ...],
        values: dict[str, object],
    ) -> bool:
        values = {**values, "fact_sha256": fact_fingerprint(values)}
        columns = tuple(values)
        placeholders = ",".join("?" for _ in columns)
        cursor = self.connection.execute(
            f'INSERT OR IGNORE INTO "{table}" ({",".join(columns)}) VALUES ({placeholders})',
            tuple(_text(values[column]) for column in columns),
        )
        if cursor.rowcount == 1:
            return True
        where = " AND ".join(f'"{column}"=?' for column in key_columns)
        existing = self.connection.execute(
            f'SELECT fact_sha256 FROM "{table}" WHERE {where}',
            tuple(_text(values[column]) for column in key_columns),
        ).fetchone()
        if existing is None or existing["fact_sha256"] != values["fact_sha256"]:
            raise ValueError(f"immutable fact conflict in {table}")
        return False

    @staticmethod
    def _envelope_values(observation: object) -> dict[str, object]:
        return {key: value for key, value in asdict(observation).items()}

    def insert_kline(self, value: PerpetualKline5m) -> bool:
        return self._insert_immutable(
            "perpetual_klines_5m", ("symbol", "event_at"), self._envelope_values(value)
        )

    def insert_open_interest(self, value: OpenInterest5m) -> bool:
        return self._insert_immutable(
            "open_interest_5m", ("symbol", "event_at"), self._envelope_values(value)
        )

    def insert_premium(self, value: PremiumSnapshot) -> bool:
        return self._insert_immutable(
            "premium_snapshots", ("symbol", "event_at"), self._envelope_values(value)
        )

    def insert_funding(self, value: FundingSettlement) -> bool:
        return self._insert_immutable(
            "funding_settlements", ("symbol", "event_at"), self._envelope_values(value)
        )

    def insert_instrument(self, value: InstrumentSnapshot) -> bool:
        return self._insert_immutable(
            "instrument_snapshots", ("symbol", "snapshot_at"), self._envelope_values(value)
        )

    def record_gap(
        self,
        *,
        family: str,
        symbol: str,
        expected_event_at: datetime,
        occurred_at: datetime,
        reason_code: str,
    ) -> None:
        self.connection.execute(
            """INSERT OR IGNORE INTO collection_gap_events
               (family,symbol,expected_event_at,event_type,occurred_at,reason_code)
               VALUES (?,?,?,'DETECTED',?,?)""",
            (family, symbol, expected_event_at.isoformat(), occurred_at.isoformat(), reason_code),
        )

    def begin_run(
        self, *, run_id: str, started_at: datetime, target_event_at: datetime
    ) -> None:
        self.connection.execute(
            """INSERT INTO collection_runs
               (run_id,started_at,status,target_event_at,details_json)
               VALUES (?,?,'RUNNING',?,'{}')""",
            (run_id, started_at.isoformat(), target_event_at.isoformat()),
        )

    def complete_run(
        self,
        *,
        run_id: str,
        completed_at: datetime,
        status: str,
        details: dict[str, object],
    ) -> None:
        if status not in {"COMPLETE", "DEGRADED", "FAILED"}:
            raise ValueError("invalid collection run status")
        cursor = self.connection.execute(
            """UPDATE collection_runs
               SET completed_at=?, status=?, details_json=?
               WHERE run_id=? AND status='RUNNING'""",
            (
                completed_at.isoformat(), status,
                json.dumps(details, sort_keys=True, separators=(",", ":")), run_id,
            ),
        )
        if cursor.rowcount != 1:
            raise ValueError("collection run is missing or already terminal")

    def record_recovery(
        self, *, family: str, symbol: str, event_at: datetime, occurred_at: datetime
    ) -> None:
        detected = self.connection.execute(
            """SELECT 1 FROM collection_gap_events
               WHERE family=? AND symbol=? AND expected_event_at=? AND event_type='DETECTED'""",
            (family, symbol, event_at.isoformat()),
        ).fetchone()
        if detected:
            self.connection.execute(
                """INSERT OR IGNORE INTO collection_gap_events
                   (family,symbol,expected_event_at,event_type,occurred_at,reason_code)
                   VALUES (?,?,?,'RECOVERED',?,'LATE_FACT_OBSERVED')""",
                (family, symbol, event_at.isoformat(), occurred_at.isoformat()),
            )

    def missing_panel_symbols(
        self,
        *,
        family: str,
        target_event_at: datetime,
        eligible_symbols: tuple[str, ...],
    ) -> tuple[str, ...]:
        if family == "KLINE_5M":
            table = "perpetual_klines_5m"
            event_at = target_event_at
        elif family == "OPEN_INTEREST_5M":
            table = "open_interest_5m"
            event_at = target_event_at + timedelta(minutes=5)
        else:
            raise ValueError("unsupported panel family")
        observed = {
            str(row["symbol"])
            for row in self.connection.execute(
                f'SELECT symbol FROM "{table}" WHERE event_at=?',
                (event_at.astimezone(timezone.utc).isoformat(),),
            )
        }
        return tuple(symbol for symbol in eligible_symbols if symbol not in observed)

    def commit(self) -> None:
        self.connection.commit()

    def quick_check(self) -> str:
        return str(self.connection.execute("PRAGMA quick_check").fetchone()[0])

    def health(self, *, cohort_size: int, eligible_size: int) -> dict[str, Any]:
        families = {
            "KLINE_5M": "perpetual_klines_5m",
            "OPEN_INTEREST_5M": "open_interest_5m",
            "PREMIUM_SNAPSHOT": "premium_snapshots",
            "FUNDING_SETTLEMENT": "funding_settlements",
            "INSTRUMENT_SNAPSHOT": "instrument_snapshots",
        }
        family_health: dict[str, Any] = {}
        for family, table in families.items():
            time_column = "snapshot_at" if table == "instrument_snapshots" else "event_at"
            latest = self.connection.execute(
                f'SELECT MAX("{time_column}") FROM "{table}"'
            ).fetchone()[0]
            coverage = 0
            if family == "FUNDING_SETTLEMENT":
                coverage = int(self.connection.execute(
                    'SELECT COUNT(DISTINCT symbol) FROM "funding_settlements"'
                ).fetchone()[0])
            elif latest is not None:
                coverage = int(self.connection.execute(
                    f'SELECT COUNT(DISTINCT symbol) FROM "{table}" WHERE "{time_column}"=?',
                    (latest,),
                ).fetchone()[0])
            family_health[family] = {
                "latest_event_at": latest,
                "latest_symbol_count": coverage,
                "expected_symbol_count": (
                    cohort_size if family == "INSTRUMENT_SNAPSHOT" else eligible_size
                ),
            }
            if family == "FUNDING_SETTLEMENT":
                counts = [
                    int(row[0]) for row in self.connection.execute(
                        "SELECT COUNT(*) FROM funding_settlements GROUP BY symbol"
                    )
                ]
                family_health[family]["minimum_observations_per_symbol"] = (
                    min(counts) if counts else 0
                )
                family_health[family]["maximum_observations_per_symbol"] = (
                    max(counts) if counts else 0
                )
        unresolved = int(self.connection.execute(
            """SELECT COUNT(*) FROM collection_gap_events detected
               WHERE detected.event_type='DETECTED' AND NOT EXISTS (
                   SELECT 1 FROM collection_gap_events recovered
                   WHERE recovered.family=detected.family
                     AND recovered.symbol=detected.symbol
                     AND recovered.expected_event_at=detected.expected_event_at
                     AND recovered.event_type='RECOVERED'
               )"""
        ).fetchone()[0])
        storage_files = (
            self.path,
            Path(str(self.path) + "-wal"),
            Path(str(self.path) + "-shm"),
        )
        return {
            "schema_version": SCHEMA_VERSION,
            "quick_check": self.quick_check(),
            "database_size_bytes": sum(
                path.stat().st_size for path in storage_files if path.exists()
            ),
            "family_health": family_health,
            "unresolved_gap_count": unresolved,
        }
