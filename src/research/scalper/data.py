from __future__ import annotations

from collections import defaultdict
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from typing import Protocol, Sequence

from .models import Candle, Dataset, DatasetIssue


UTC = timezone.utc


class DataContractError(ValueError):
    pass


class MarketDataProvider(Protocol):
    def load(self) -> Dataset: ...


def parse_utc(value: str) -> datetime:
    stripped = value.strip()
    if stripped.isdigit():
        integer = int(stripped)
        seconds = integer / 1000 if integer > 10_000_000_000 else integer
        return datetime.fromtimestamp(seconds, tz=UTC)
    parsed = datetime.fromisoformat(stripped.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise DataContractError(f"timestamp lacks timezone: {value}")
    return parsed.astimezone(UTC)


def _file_hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_candles(candles: Sequence[Candle], interval_minutes: int = 5) -> tuple[DatasetIssue, ...]:
    issues: list[DatasetIssue] = []
    grouped: dict[str, list[Candle]] = defaultdict(list)
    for candle in candles:
        grouped[candle.symbol].append(candle)
        if candle.timestamp_open.second != 0 or candle.timestamp_open.microsecond != 0 or candle.timestamp_open.minute % interval_minutes != 0:
            issues.append(DatasetIssue("INVALID_ALIGNMENT", candle.symbol, candle.timestamp_open, "open timestamp is not UTC 5m aligned"))
        if candle.timestamp_close - candle.timestamp_open != timedelta(minutes=interval_minutes):
            issues.append(DatasetIssue("INVALID_DURATION", candle.symbol, candle.timestamp_open, "candle duration differs from 5m"))
        if min(candle.open, candle.high, candle.low, candle.close) <= 0:
            issues.append(DatasetIssue("NON_POSITIVE_PRICE", candle.symbol, candle.timestamp_open, "OHLC must be positive"))
        if candle.low > min(candle.open, candle.close) or candle.high < max(candle.open, candle.close) or candle.low > candle.high:
            issues.append(DatasetIssue("INVALID_OHLC", candle.symbol, candle.timestamp_open, "OHLC envelope is invalid"))
        if candle.volume is not None and candle.volume < 0:
            issues.append(DatasetIssue("INVALID_VOLUME", candle.symbol, candle.timestamp_open, "volume cannot be negative"))
    expected = timedelta(minutes=interval_minutes)
    for symbol, rows in grouped.items():
        ordered = sorted(rows, key=lambda candle: candle.timestamp_open)
        seen: set[datetime] = set()
        for index, candle in enumerate(ordered):
            if candle.timestamp_open in seen:
                issues.append(DatasetIssue("DUPLICATE_BAR", symbol, candle.timestamp_open, "duplicate open timestamp"))
            seen.add(candle.timestamp_open)
            if index and candle.timestamp_open != ordered[index - 1].timestamp_open + expected:
                issues.append(DatasetIssue("MISSING_BAR", symbol, ordered[index - 1].timestamp_close, f"next open is {candle.timestamp_open.isoformat()}"))
    return tuple(issues)


@dataclass(frozen=True, slots=True)
class LocalCsvProvider:
    path: Path
    strict: bool = True

    def load(self) -> Dataset:
        files = sorted(self.path.glob("*.csv")) if self.path.is_dir() else [self.path]
        if not files or any(not path.exists() for path in files):
            raise FileNotFoundError(self.path)
        candles: list[Candle] = []
        hashes: dict[str, str] = {}
        required = {"timestamp_open", "timestamp_close", "open", "high", "low", "close", "volume", "symbol", "timeframe"}
        for path in files:
            hashes[str(path.resolve())] = _file_hash(path)
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                reader = csv.DictReader(handle)
                if reader.fieldnames is None or not required.issubset(reader.fieldnames):
                    missing = sorted(required - set(reader.fieldnames or ()))
                    raise DataContractError(f"{path}: missing columns {missing}")
                for row in reader:
                    if row["timeframe"] != "5m":
                        raise DataContractError(f"{path}: only canonical 5m input is accepted")
                    raw_volume = row["volume"].strip()
                    candles.append(
                        Candle(
                            timestamp_open=parse_utc(row["timestamp_open"]),
                            timestamp_close=parse_utc(row["timestamp_close"]),
                            open=float(row["open"]),
                            high=float(row["high"]),
                            low=float(row["low"]),
                            close=float(row["close"]),
                            volume=None if raw_volume == "" else float(raw_volume),
                            symbol=row["symbol"].strip(),
                            timeframe="5m",
                        )
                    )
        candles.sort(key=lambda candle: (candle.symbol, candle.timestamp_open))
        issues = validate_candles(candles)
        if self.strict and issues:
            summary = ", ".join(f"{issue.code}:{issue.symbol}:{issue.timestamp}" for issue in issues[:10])
            raise DataContractError(f"dataset validation failed ({len(issues)} issues): {summary}")
        return Dataset(tuple(candles), tuple(str(path.resolve()) for path in files), hashes, issues)


def aggregate_complete(candles: Sequence[Candle], minutes: int) -> list[Candle]:
    if minutes not in (15, 60):
        raise ValueError("only frozen 15m and 60m aggregation is supported")
    expected_count = minutes // 5
    buckets: dict[tuple[str, datetime], list[Candle]] = defaultdict(list)
    for candle in candles:
        minute = (candle.timestamp_open.minute // minutes) * minutes if minutes < 60 else 0
        bucket_open = candle.timestamp_open.replace(minute=minute, second=0, microsecond=0)
        buckets[(candle.symbol, bucket_open)].append(candle)
    output: list[Candle] = []
    for (symbol, bucket_open), rows in sorted(buckets.items()):
        ordered = sorted(rows, key=lambda candle: candle.timestamp_open)
        expected_opens = [bucket_open + timedelta(minutes=5 * offset) for offset in range(expected_count)]
        if len(ordered) != expected_count or [row.timestamp_open for row in ordered] != expected_opens:
            continue
        output.append(
            Candle(
                timestamp_open=bucket_open,
                timestamp_close=bucket_open + timedelta(minutes=minutes),
                open=ordered[0].open,
                high=max(row.high for row in ordered),
                low=min(row.low for row in ordered),
                close=ordered[-1].close,
                volume=None if any(row.volume is None for row in ordered) else sum(row.volume or 0.0 for row in ordered),
                symbol=symbol,
                timeframe=f"{minutes}m" if minutes != 60 else "1h",
            )
        )
    return output


def partition_by_symbol(candles: Sequence[Candle]) -> dict[str, list[Candle]]:
    grouped: dict[str, list[Candle]] = defaultdict(list)
    for candle in candles:
        grouped[candle.symbol].append(candle)
    return {symbol: sorted(rows, key=lambda candle: candle.timestamp_open) for symbol, rows in sorted(grouped.items())}
