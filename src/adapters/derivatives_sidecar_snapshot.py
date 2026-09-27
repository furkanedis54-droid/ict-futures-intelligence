"""Read-only, cutoff-bound projection of the derivatives sidecar database."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
from pathlib import Path
import sqlite3
from typing import Any, Callable, TypeVar
from urllib.parse import quote

from adapters.derivatives_sidecar_store import (
    REQUIRED_TABLES,
    SCHEMA_VERSION,
    fact_fingerprint,
)
from data.derivative_observations import (
    FundingSettlement,
    InstrumentSnapshot,
    OpenInterest5m,
    PerpetualKline5m,
    PremiumSnapshot,
)


T = TypeVar("T")


def _utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return _utc(parsed, "stored timestamp")


def _optional_datetime(value: str | None) -> datetime | None:
    return None if value is None else _datetime(value)


def _optional_decimal(value: str | None) -> Decimal | None:
    return None if value is None else Decimal(value)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class DerivativesSidecarSnapshot:
    database_path: str
    database_sha256: str
    schema_version: int
    cutoff_at: datetime
    cohort: tuple[str, ...]
    klines: tuple[PerpetualKline5m, ...]
    open_interest: tuple[OpenInterest5m, ...]
    premiums: tuple[PremiumSnapshot, ...]
    funding: tuple[FundingSettlement, ...]
    instruments: tuple[InstrumentSnapshot, ...]
    symbols_without_instrument_snapshot: tuple[str, ...]
    quick_check: str = "ok"
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class SnapshotResourceLimits:
    """Pre-materialization ceilings for a bounded immutable projection."""

    maximum_database_bytes: int = 8_000_000_000
    maximum_symbols: int = 100
    maximum_klines: int = 1_000_000
    maximum_open_interest: int = 1_000_000
    maximum_premiums: int = 1_000_000
    maximum_funding: int = 20_000
    maximum_instruments: int = 1_000
    maximum_total_facts: int = 3_021_000

    def __post_init__(self) -> None:
        values = (
            self.maximum_database_bytes,
            self.maximum_symbols,
            self.maximum_klines,
            self.maximum_open_interest,
            self.maximum_premiums,
            self.maximum_funding,
            self.maximum_instruments,
            self.maximum_total_facts,
        )
        if any(not isinstance(value, int) or isinstance(value, bool) or value <= 0 for value in values):
            raise ValueError("snapshot resource ceilings must be positive integers")


def _verify_fact(row: sqlite3.Row) -> None:
    payload = {
        key: row[key]
        for key in row.keys()
        if key != "fact_sha256"
    }
    if fact_fingerprint(payload) != row["fact_sha256"]:
        raise ValueError("sidecar semantic fact hash mismatch")


def _envelope(row: sqlite3.Row) -> dict[str, Any]:
    _verify_fact(row)
    return {
        "symbol": str(row["symbol"]),
        "event_at": _datetime(row["event_at"]),
        "available_at": _datetime(row["available_at"]),
        "received_at": _datetime(row["received_at"]),
        "raw_sha256": str(row["raw_sha256"]),
        "quality": str(row["quality"]),
    }


def _kline(row: sqlite3.Row) -> PerpetualKline5m:
    return PerpetualKline5m(
        **_envelope(row),
        open=Decimal(row["open"]),
        high=Decimal(row["high"]),
        low=Decimal(row["low"]),
        close=Decimal(row["close"]),
        base_volume=Decimal(row["base_volume"]),
        quote_volume=Decimal(row["quote_volume"]),
        trade_count=int(row["trade_count"]),
        taker_buy_base=Decimal(row["taker_buy_base"]),
        taker_buy_quote=Decimal(row["taker_buy_quote"]),
    )


def _oi(row: sqlite3.Row) -> OpenInterest5m:
    return OpenInterest5m(
        **_envelope(row),
        contracts=Decimal(row["contracts"]),
        quote_value=Decimal(row["quote_value"]),
    )


def _premium(row: sqlite3.Row) -> PremiumSnapshot:
    return PremiumSnapshot(
        **_envelope(row),
        mark_price=Decimal(row["mark_price"]),
        index_price=Decimal(row["index_price"]),
        basis=Decimal(row["basis"]),
        indicative_funding_rate=Decimal(row["indicative_funding_rate"]),
        interest_rate=Decimal(row["interest_rate"]),
        next_funding_at=_datetime(row["next_funding_at"]),
    )


def _funding(row: sqlite3.Row) -> FundingSettlement:
    return FundingSettlement(
        **_envelope(row),
        funding_rate=Decimal(row["funding_rate"]),
        mark_price=_optional_decimal(row["mark_price"]),
    )


def _instrument(row: sqlite3.Row) -> InstrumentSnapshot:
    _verify_fact(row)
    result = InstrumentSnapshot(
        symbol=str(row["symbol"]),
        snapshot_at=_datetime(row["snapshot_at"]),
        available_at=_datetime(row["available_at"]),
        received_at=_datetime(row["received_at"]),
        status=str(row["status"]),
        eligible=bool(row["eligible"]),
        onboard_at=_optional_datetime(row["onboard_at"]),
        delivery_at=_optional_datetime(row["delivery_at"]),
        tick_size=_optional_decimal(row["tick_size"]),
        quantity_step=_optional_decimal(row["quantity_step"]),
        minimum_notional=_optional_decimal(row["minimum_notional"]),
        raw_sha256=str(row["raw_sha256"]),
    )
    if result.available_at < result.snapshot_at or result.received_at < result.snapshot_at:
        raise ValueError("instrument provenance precedes snapshot event time")
    return result


def _load(
    connection: sqlite3.Connection,
    *,
    table: str,
    time_column: str,
    cutoff_text: str,
    cohort: tuple[str, ...],
    factory: Callable[[sqlite3.Row], T],
) -> tuple[T, ...]:
    placeholders = ",".join("?" for _ in cohort)
    rows = connection.execute(
        f'''SELECT * FROM "{table}"
            WHERE symbol IN ({placeholders})
              AND "{time_column}" <= ?
              AND available_at <= ?
              AND received_at <= ?
            ORDER BY symbol, "{time_column}"''',
        (*cohort, cutoff_text, cutoff_text, cutoff_text),
    ).fetchall()
    return tuple(factory(row) for row in rows)


def _count(
    connection: sqlite3.Connection,
    *,
    table: str,
    time_column: str,
    cutoff_text: str,
    cohort: tuple[str, ...],
) -> int:
    placeholders = ",".join("?" for _ in cohort)
    return int(
        connection.execute(
            f'''SELECT COUNT(*) FROM "{table}"
                WHERE symbol IN ({placeholders})
                  AND "{time_column}" <= ?
                  AND available_at <= ?
                  AND received_at <= ?''',
            (*cohort, cutoff_text, cutoff_text, cutoff_text),
        ).fetchone()[0]
    )


def load_cutoff_snapshot(
    database_path: str | Path,
    *,
    cutoff_at: datetime,
    cohort: tuple[str, ...],
    resource_limits: SnapshotResourceLimits | None = None,
) -> DerivativesSidecarSnapshot:
    """Load a deterministic snapshot without writing or observing future rows."""
    path = Path(database_path).resolve()
    cutoff_at = _utc(cutoff_at, "cutoff_at")
    if not path.is_file():
        raise FileNotFoundError(path)
    if resource_limits is not None and path.stat().st_size > resource_limits.maximum_database_bytes:
        raise ValueError("sidecar database exceeds the frozen resource ceiling")
    auxiliary = (Path(str(path) + "-wal"), Path(str(path) + "-shm"))
    if any(item.exists() and item.stat().st_size for item in auxiliary):
        raise ValueError("snapshot input must be a closed immutable SQLite backup")
    if not cohort or len(cohort) != len(set(cohort)):
        raise ValueError("cohort must be non-empty and unique")
    if any(not symbol or symbol != symbol.upper() for symbol in cohort):
        raise ValueError("cohort symbols must be non-empty uppercase values")
    if resource_limits is not None and len(cohort) > resource_limits.maximum_symbols:
        raise ValueError("snapshot cohort exceeds the frozen symbol ceiling")
    before_hash = _sha256(path)
    uri = f"file:{quote(path.as_posix(), safe='/:')}?mode=ro&immutable=1"
    connection = sqlite3.connect(uri, uri=True, timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        connection.execute("BEGIN")
        quick_check = str(connection.execute("PRAGMA quick_check").fetchone()[0])
        if quick_check != "ok":
            raise ValueError("sidecar database quick_check failed")
        if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("sidecar database foreign-key integrity failed")
        schema_version = int(connection.execute("PRAGMA user_version").fetchone()[0])
        if schema_version != SCHEMA_VERSION:
            raise ValueError("sidecar schema version mismatch")
        tables = {
            str(row[0])
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        missing = set(REQUIRED_TABLES) - tables
        if missing:
            raise ValueError(f"sidecar database missing required tables: {sorted(missing)}")
        cutoff_text = cutoff_at.isoformat()
        if resource_limits is not None:
            count_specs = {
                "klines": ("perpetual_klines_5m", "event_at", resource_limits.maximum_klines),
                "open_interest": ("open_interest_5m", "event_at", resource_limits.maximum_open_interest),
                "premiums": ("premium_snapshots", "event_at", resource_limits.maximum_premiums),
                "funding": ("funding_settlements", "event_at", resource_limits.maximum_funding),
                "instruments": ("instrument_snapshots", "snapshot_at", resource_limits.maximum_instruments),
            }
            fact_counts = {
                name: _count(
                    connection,
                    table=table,
                    time_column=time_column,
                    cutoff_text=cutoff_text,
                    cohort=cohort,
                )
                for name, (table, time_column, _) in count_specs.items()
            }
            exceeded = {
                name: (fact_counts[name], maximum)
                for name, (_, _, maximum) in count_specs.items()
                if fact_counts[name] > maximum
            }
            if exceeded:
                raise ValueError(f"sidecar fact family exceeds resource ceiling: {exceeded}")
            if sum(fact_counts.values()) > resource_limits.maximum_total_facts:
                raise ValueError("sidecar total facts exceed the frozen resource ceiling")
        klines = _load(
            connection, table="perpetual_klines_5m", time_column="event_at",
            cutoff_text=cutoff_text, cohort=cohort, factory=_kline,
        )
        open_interest = _load(
            connection, table="open_interest_5m", time_column="event_at",
            cutoff_text=cutoff_text, cohort=cohort, factory=_oi,
        )
        premiums = _load(
            connection, table="premium_snapshots", time_column="event_at",
            cutoff_text=cutoff_text, cohort=cohort, factory=_premium,
        )
        funding = _load(
            connection, table="funding_settlements", time_column="event_at",
            cutoff_text=cutoff_text, cohort=cohort, factory=_funding,
        )
        instruments = _load(
            connection, table="instrument_snapshots", time_column="snapshot_at",
            cutoff_text=cutoff_text, cohort=cohort, factory=_instrument,
        )
        connection.rollback()
    finally:
        connection.close()
    after_hash = _sha256(path)
    if after_hash != before_hash:
        raise ValueError("sidecar database changed during snapshot projection")
    instrument_symbols = {item.symbol for item in instruments}
    return DerivativesSidecarSnapshot(
        database_path=str(path),
        database_sha256=before_hash,
        schema_version=schema_version,
        cutoff_at=cutoff_at,
        cohort=cohort,
        klines=klines,
        open_interest=open_interest,
        premiums=premiums,
        funding=funding,
        instruments=instruments,
        symbols_without_instrument_snapshot=tuple(
            symbol for symbol in cohort if symbol not in instrument_symbols
        ),
        quick_check=quick_check,
    )
