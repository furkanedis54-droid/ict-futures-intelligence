"""Observation-only, no-CSV TradingView Pine Log parity bridge.

No trading decision imports this module. A missing or truncated log is never a
successful real-Pine comparison.
"""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from typing import Any, Callable
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .golden import (
    GoldenDataError, LEVEL_FIELDS, PAGES, _combine_reports, _iso_ms,
    _plan_rows_from_logs, _python_expected_series, _read_csv, _record_report,
    _series_level_report, _setup_identity_report, parse_pine_log,
)
from .models import ParityStatus


LOG_SCHEMA = "1.3.0"
BAR_MS = 300_000
MIN_WARMUP_BARS = 750
MAX_LOG_BARS = 200
PARAM_KEYS = (
    "atr_fast_length", "directional_efficiency_length", "directional_efficiency_threshold",
    "pivot_flank", "volatility_compressed_max", "volatility_normal_max_exclusive",
    "volatility_expanding_max_exclusive", "shock_ratio", "micro_window",
    "displacement_minimum", "setup_ttl_bars", "retest_tolerance_atr",
    "minimum_net_rr", "relative_volume_positive", "relative_volume_negative",
    "entry_fee_pct", "exit_fee_pct", "entry_slippage_pct", "exit_slippage_pct",
    "round_trip_spread_pct", "outcome_horizon_bars",
)
RECORD_FIELDS = {
    "P5D_CORE": ("sequence", "time_close", "bar_index", "open", "high", "low", "close", "volume") + PAGES["CORE"][1:],
    "P5D_STRUCT": ("sequence", "time_close") + PAGES["STRUCTURE"] + PAGES["ACTIVE"][2:10],
    "P5D_STATE": ("sequence", "time_close") + PAGES["STATE"],
    "P5D_SETUPS": ("sequence", "time_close") + PAGES["SETUP_A"] + PAGES["SETUP_B"],
}

_GROUPED_NUMBER = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?")


def normalize_tradingview_log(source: Path, destination: Path) -> dict[str, Any]:
    """Unwrap TradingView's Tarih,Mesaj CSV without touching the original.

    TradingView renders some integer log arguments with thousands separators.
    Only complete numeric tokens are de-grouped; exact string identities are
    left byte-for-byte intact after CSV unquoting.
    """
    with source.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        first = next(rows, None)
        if first is None:
            raise GoldenDataError("empty supplied Pine evidence")
        wrapped = len(first) == 2 and first[0].strip().casefold() in {"tarih", "date", "time"} and first[1].strip().casefold() in {"mesaj", "message"}
        messages: list[str] = []
        if wrapped:
            for line_number, row in enumerate(rows, start=2):
                if len(row) != 2:
                    raise GoldenDataError(f"malformed TradingView CSV row {line_number}")
                offset = row[1].find("P5D_")
                if offset >= 0:
                    messages.append(row[1][offset:])
        else:
            for raw in source.read_text(encoding="utf-8-sig").splitlines():
                offset = raw.find("P5D_")
                if offset >= 0:
                    messages.append(raw[offset:].strip().strip('"'))
    if not messages:
        raise GoldenDataError("supplied file contains no P5D records")
    normalized = ["|".join(field.replace(",", "") if _GROUPED_NUMBER.fullmatch(field) else field for field in message.split("|")) for message in messages]
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(normalized) + "\n", encoding="utf-8", newline="\n")
    return {"original_sha256": sha256(source.read_bytes()).hexdigest(), "normalized_sha256": sha256(destination.read_bytes()).hexdigest(), "records": len(normalized), "csv_wrapped": wrapped}


def _numeric(raw: str) -> float | int | None:
    if raw in {"NaN", "nan", "na", ""}:
        return None
    value = float(raw)
    if not -float("inf") < value < float("inf"):
        raise GoldenDataError("non-finite Pine Log value")
    return int(value) if value.is_integer() else value


def map_binance_perpetual(ticker_id: str) -> str:
    match = re.fullmatch(r"BINANCE:([A-Z0-9]+USDT)\.P", ticker_id)
    if not match:
        raise GoldenDataError(f"unsupported/unverified TradingView perpetual ticker: {ticker_id}")
    return match.group(1)


def parse_bounded_log(path: Path) -> dict[str, Any]:
    """Require one complete LOG run with four sequential records per bar."""
    if not path.exists():
        raise GoldenDataError(f"Pine log not found: {path}")
    begin: dict[str, Any] | None = None
    end: dict[str, Any] | None = None
    params: dict[str, float | int | None] | None = None
    records: dict[str, dict[int, dict[str, Any]]] = {kind: {} for kind in RECORD_FIELDS}
    for source_line in path.read_text(encoding="utf-8-sig").splitlines():
        position = source_line.find("P5D_")
        if position < 0:
            continue
        parts = source_line[position:].strip().split("|")
        kind = parts[0]
        if kind == "P5D_BEGIN":
            if len(parts) != 10 or begin is not None:
                raise GoldenDataError("missing fields or duplicate P5D_BEGIN")
            if parts[1] != LOG_SCHEMA or parts[4] != "5":
                raise GoldenDataError("wrong Pine Log schema or timeframe")
            begin = dict(schema=parts[1], ticker_id=parts[2], mintick=float(parts[3]), timeframe=parts[4], config_fingerprint=parts[5], requested_start=int(parts[6]), requested_end=int(parts[7]), first_bar_index=int(parts[8]), first_close=int(parts[9]))
            map_binance_perpetual(begin["ticker_id"])
            if begin["mintick"] <= 0 or begin["requested_start"] >= begin["requested_end"]:
                raise GoldenDataError("invalid tick or LOG window")
            if begin["first_bar_index"] < MIN_WARMUP_BARS:
                raise GoldenDataError("TradingView loaded fewer than 750 bars before parity start")
        elif kind == "P5D_END":
            if len(parts) != 6 or end is not None:
                raise GoldenDataError("missing fields or duplicate P5D_END")
            if parts[1] != LOG_SCHEMA:
                raise GoldenDataError("wrong P5D_END schema")
            end = dict(count=int(parts[2]), overflow=int(parts[3]), next_close=int(parts[4]), requested_end=int(parts[5]))
        elif kind == "P5D_PARAMS":
            if len(parts) != len(PARAM_KEYS) + 1 or params is not None:
                raise GoldenDataError("missing fields or duplicate P5D_PARAMS")
            params = {key: _numeric(value) for key, value in zip(PARAM_KEYS, parts[1:], strict=True)}
        elif kind in RECORD_FIELDS:
            fields = RECORD_FIELDS[kind]
            if len(parts) != len(fields) + 1:
                raise GoldenDataError(f"malformed {kind}: expected {len(fields)} fields")
            row = {key: _numeric(raw) for key, raw in zip(fields, parts[1:], strict=True)}
            sequence = row["sequence"]
            if not isinstance(sequence, int) or sequence < 1:
                raise GoldenDataError(f"invalid {kind} sequence")
            if sequence in records[kind]:
                raise GoldenDataError(f"duplicate {kind} sequence {sequence}")
            records[kind][sequence] = row
    if begin is None or end is None or params is None:
        raise GoldenDataError("Pine Log truncated: P5D_BEGIN, P5D_PARAMS or P5D_END missing")
    if end["overflow"] != 0 or end["count"] > MAX_LOG_BARS:
        raise GoldenDataError("Pine LOG window exceeded 200-bar cap")
    if end["requested_end"] != begin["requested_end"] or end["next_close"] <= begin["requested_end"]:
        raise GoldenDataError("P5D_END does not close declared window")
    count = end["count"]
    if count < 1:
        raise GoldenDataError("empty Pine LOG window")
    expected = set(range(1, count + 1))
    if any(set(rows) != expected for rows in records.values()):
        raise GoldenDataError("Pine Log truncated or missing snapshot sequence")
    merged: list[dict[str, Any]] = []
    previous_close: int | None = None
    for sequence in range(1, count + 1):
        rows = [records[kind][sequence] for kind in RECORD_FIELDS]
        close_times = {row["time_close"] for row in rows}
        if len(close_times) != 1:
            raise GoldenDataError(f"snapshot timestamp mismatch at sequence {sequence}")
        close_ms = rows[0]["time_close"]
        if not isinstance(close_ms, int) or (previous_close is not None and close_ms - previous_close != BAR_MS):
            raise GoldenDataError("missing/non-contiguous 5m snapshot")
        if not begin["requested_start"] <= close_ms <= begin["requested_end"]:
            raise GoldenDataError("snapshot outside declared window")
        if rows[0]["bar_index"] != begin["first_bar_index"] + sequence - 1:
            raise GoldenDataError("Pine bar_index sequence differs from declared origin")
        previous_close = close_ms
        snapshot = {key: value for row in rows for key, value in row.items()}
        snapshot["active_new_15m_publish"] = snapshot["new_15m_publish"]
        snapshot["active_s15_publication_time"] = snapshot["s15_publication_time"]
        snapshot["active_directional_state"] = snapshot["directional_state"]
        snapshot["active_regime_epoch"] = snapshot["regime_epoch"]
        merged.append(snapshot)
    if merged[0]["time_close"] != begin["first_close"]:
        raise GoldenDataError("P5D_BEGIN does not match first snapshot")
    if end["next_close"] != merged[-1]["time_close"] + BAR_MS:
        raise GoldenDataError("Pine Log truncated or missing a final 5m snapshot")
    return {"begin": begin, "params": params, "end": end, "series": merged, "sparse": parse_pine_log(path), "log_sha256": sha256(path.read_bytes()).hexdigest()}


def validate_frozen_params(parsed: dict[str, Any], config: Any) -> None:
    for key in PARAM_KEYS:
        observed = parsed["params"][key]
        expected = getattr(config, key)
        if observed is None or abs(float(observed) - float(expected)) > 1e-12:
            raise GoldenDataError(f"Pine input {key}={observed} differs from frozen config {expected}")


def required_ohlcv_range(parsed: dict[str, Any]) -> tuple[int, int]:
    """Rebuild the exact loaded-history index origin and 48 outcome bars.

    Pine IDs and some structural state use global bar_index. An arbitrary
    1000-bar Python warm-up would shift those identities; first_bar_index from
    P5D_BEGIN pins the true start of the TradingView execution dataset.
    """
    first_close = int(parsed["series"][0]["time_close"])
    final_close = int(parsed["series"][-1]["time_close"])
    first_open = first_close - (int(parsed["begin"]["first_bar_index"]) + 1) * BAR_MS
    return first_open, final_close + 47 * BAR_MS


def feed_equivalence(parsed: dict[str, Any], candles: list[dict[str, Any]]) -> dict[str, Any]:
    by_close = {int(row["timestamp_close"]): row for row in candles}
    tick = float(parsed["begin"]["mintick"])
    for checkpoint in parsed["series"]:
        stamp = int(checkpoint["time_close"])
        market = by_close.get(stamp)
        if market is None:
            return {"status": "DATA_FEED_MISMATCH", "timestamp": stamp, "field": "timestamp_close", "pine_value": stamp, "binance_value": None}
        for field in ("open", "high", "low", "close", "volume"):
            left = checkpoint[field]
            right = None if market[field] is None else float(market[field])
            tolerance = max(1e-8, abs(float(left)) * 1e-9) if field == "volume" and left is not None else tick / 2
            if left is None or right is None or abs(float(left) - right) > tolerance:
                return {"status": "DATA_FEED_MISMATCH", "timestamp": stamp, "field": field, "pine_value": left, "binance_value": right, "tolerance": tolerance}
    return {"status": "FEED_EQUIVALENT", "checkpoints": len(parsed["series"]), "price_tolerance": tick / 2, "volume_tolerance": "max(1e-8, abs(volume)*1e-9)"}


def fetch_binance_usdm_5m(symbol: str, first_open: int, last_open: int, cache_dir: Path, *, reader: Callable[[str], bytes] | None = None, pause: Callable[[float], None] = time.sleep) -> tuple[list[list[Any]], dict[str, Any]]:
    """Public USD-M klines only; raw pages are hash-bound and cached."""
    if not re.fullmatch(r"[A-Z0-9]+USDT", symbol) or first_open > last_open or first_open % BAR_MS or last_open % BAR_MS:
        raise GoldenDataError("invalid Binance symbol or 5m range")
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = sha256(f"USDM|{symbol}|5m|{first_open}|{last_open}".encode()).hexdigest()[:24]
    cache = cache_dir / f"{key}.json"
    should_cache = False
    if cache.exists():
        raw = cache.read_bytes()
        source = "CACHE"
    else:
        if reader is None:
            def reader(url: str) -> bytes:
                with urlopen(Request(url, headers={"User-Agent": "pro-scalper-parity/1.2"}), timeout=20) as response:
                    return response.read()
        pages: list[list[Any]] = []
        cursor = first_open
        while cursor <= last_open:
            limit = min(1000, (last_open - cursor) // BAR_MS + 1)
            url = "https://fapi.binance.com/fapi/v1/klines?" + urlencode({"symbol": symbol, "interval": "5m", "startTime": cursor, "endTime": last_open + BAR_MS - 1, "limit": limit})
            payload = json.loads(reader(url))
            if not isinstance(payload, list) or not payload:
                raise GoldenDataError(f"empty/invalid Binance response at {cursor}")
            pages.extend(payload)
            next_cursor = int(payload[-1][0]) + BAR_MS
            if next_cursor <= cursor:
                raise GoldenDataError("Binance pagination did not advance")
            cursor = next_cursor
            if cursor <= last_open:
                pause(0.25)
        raw = json.dumps(pages, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
        should_cache = True
        source = "NETWORK"
    rows = json.loads(raw)
    expected = list(range(first_open, last_open + BAR_MS, BAR_MS))
    observed = [int(row[0]) for row in rows]
    if observed != expected or any(len(row) < 7 or int(row[6]) != int(row[0]) + BAR_MS - 1 for row in rows):
        raise GoldenDataError("Binance data contains a missing, duplicate, misaligned or invalid 5m bar")
    if should_cache:
        cache.write_bytes(raw)
    return rows, {"source": source, "sha256": sha256(raw).hexdigest(), "cache_file": str(cache), "symbol": symbol, "first_open": first_open, "last_open": last_open, "rows": len(rows)}


def canonical_rows(raw: list[list[Any]], symbol: str) -> list[dict[str, Any]]:
    return [{"timestamp_open": int(row[0]), "timestamp_close": int(row[0]) + BAR_MS, "open": row[1], "high": row[2], "low": row[3], "close": row[4], "volume": row[5], "symbol": symbol, "timeframe": "5m"} for row in raw]


def write_canonical_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("timestamp_open", "timestamp_close", "open", "high", "low", "close", "volume", "symbol", "timeframe"), lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({**row, "timestamp_open": datetime.fromtimestamp(row["timestamp_open"] / 1000, timezone.utc).isoformat().replace("+00:00", "Z"), "timestamp_close": datetime.fromtimestamp(row["timestamp_close"] / 1000, timezone.utc).isoformat().replace("+00:00", "Z")})


def compare_log_to_python(parsed: dict[str, Any], python_output: Path) -> dict[str, Any]:
    begin = parsed["begin"]
    start, end = parsed["series"][0]["time_close"], parsed["series"][-1]["time_close"]
    pine_series = {int(row["time_close"]): row for row in parsed["series"]}
    python_series = {int(row["time_close"]): row for row in _python_expected_series(python_output) if start <= int(row["time_close"]) <= end}
    levels = {name: _series_level_report(name, fields, pine_series, python_series, begin["mintick"]) for name, fields in LEVEL_FIELDS.items()}
    logs = parsed["sparse"]
    python_events = _read_csv(python_output / "events.csv")
    levels["LEVEL_4_SETUPS"] = _combine_reports("LEVEL_4_SETUPS", levels.pop("LEVEL_4_SETUPS"), _setup_identity_report(logs["setups"], logs["terminals"], python_events, start, end))
    pine_plans = [row for row in _plan_rows_from_logs(logs["plans"]) if start <= int(row["plan_time"]) <= end]
    python_plans = [row for row in _read_csv(python_output / "plans.csv") if start <= _iso_ms(row["plan_time"]) <= end]
    levels["LEVEL_5_PLANS"] = _record_report("LEVEL_5_PLANS", pine_plans, python_plans, "plan_id", {"net_rr"}, begin["mintick"])
    ids = {row["plan_id"] for row in pine_plans} | {row["plan_id"] for row in python_plans}
    outcome_names = {"0": "PENDING", "1": "TARGET", "2": "STOP", "3": "AMBIGUOUS", "4": "EXPIRED"}
    pine_outcomes = [{**row, "status": outcome_names[row["status"]], "outcome_time": int(row["outcome_time"])} for row in logs["outcomes"] if row["plan_id"] in ids]
    python_outcomes = [row for row in _read_csv(python_output / "outcomes.csv") if row["plan_id"] in ids]
    levels["LEVEL_6_OUTCOMES"] = _record_report("LEVEL_6_OUTCOMES", pine_outcomes, python_outcomes, "plan_id", {"planned_net_rr"}, begin["mintick"])
    mismatches = sum(level["mismatch_count"] for level in levels.values())
    complete = bool(pine_plans) and bool(pine_outcomes) and len(python_series) == len(pine_series)
    status = ParityStatus.REAL_PINE_PARITY_FAIL if mismatches else ParityStatus.REAL_PINE_PARITY_INCOMPLETE if not complete else ParityStatus.REAL_PINE_PARITY_PASS
    return {"status": status.value, "compared_bars": len(pine_series), "mismatch_count": mismatches, "first_causal_divergence": next((level["first_mismatch"] for level in levels.values() if level["first_mismatch"]), None), "levels": levels, "reason": None if complete else "plan, terminal outcome, or matching Python bars absent in bounded window"}
