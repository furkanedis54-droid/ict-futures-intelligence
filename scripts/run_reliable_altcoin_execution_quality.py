"""Collect observation-only reliable-altcoin execution-quality buckets."""

from __future__ import annotations

import argparse
from datetime import date, datetime, time as day_time, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic
from typing import Callable, Sequence


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = ROOT / "scripts"
for entry in (SRC, SCRIPTS):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from adapters.binance_client import (
    configure_public_request_telemetry,
    fetch_current_price,
    fetch_depth_execution_snapshot,
    fetch_l1_execution_snapshot,
    public_request_telemetry_snapshot,
)
from core.domain import SignalSide
from data.reliable_altcoin_execution_quality import (
    ExecutionQualityPolicy,
    aggregate_execution_quality,
    bucket_coverage_status,
    expected_execution_bucket_keys,
    load_execution_quality_policy,
    validate_bucket_sample,
)
from probe_reliable_altcoin_shards import validate_plan


class NoRegisteredBucketDue(RuntimeError):
    """The lightweight dispatcher woke outside a registered UTC bucket."""


class BucketAlreadyCaptured(RuntimeError):
    """The immutable bucket already exists; no venue request is required."""


def _atomic_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def scheduled_bucket(now: datetime, policy: ExecutionQualityPolicy) -> tuple[str, str, float] | None:
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("bucket clock must be timezone-aware")
    current = now.astimezone(timezone.utc)
    choices = []
    for bucket in policy.utc_buckets:
        hour, minute = (int(part) for part in bucket.split(":"))
        start = datetime.combine(current.date(), day_time(hour, minute), tzinfo=timezone.utc)
        lateness = (current - start).total_seconds()
        if 0 <= lateness < policy.maximum_task_start_lateness_seconds:
            choices.append((current.date().isoformat(), bucket, lateness))
    return choices[-1] if choices else None


def rotated_symbols(symbols: Sequence[str], *, utc_day: str, utc_bucket: str) -> tuple[str, ...]:
    ordered = tuple(symbols)
    if not ordered:
        raise ValueError("symbol rotation requires a non-empty cohort")
    digest = hashlib.sha256(f"{utc_day}|{utc_bucket}".encode()).digest()
    offset = int.from_bytes(digest[:8], "big") % len(ordered)
    return ordered[offset:] + ordered[:offset]


def bucket_path(root: Path, policy: ExecutionQualityPolicy, utc_day: str, utc_bucket: str) -> Path:
    return root / policy.raw_directory / utc_day / f"{utc_bucket.replace(':', '')}.json"


def collect_rows(
    symbols: Sequence[str],
    *,
    depth_notional: float,
    depth_limit: int,
    quote_fetcher: Callable[[str], float] = fetch_current_price,
    l1_fetcher: Callable[[str], object] = fetch_l1_execution_snapshot,
    depth_fetcher: Callable[..., object] = fetch_depth_execution_snapshot,
    deadline_monotonic: float | None = None,
    monotonic_clock: Callable[[], float] = monotonic,
    utc_clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
) -> list[dict]:
    rows = []
    for collection_index, symbol in enumerate(symbols):
        if deadline_monotonic is not None and monotonic_clock() >= deadline_monotonic:
            raise TimeoutError("EXECUTION_QUALITY_COLLECTION_DEADLINE_EXCEEDED")
        capture_started_at = utc_clock()
        if capture_started_at.tzinfo is None or capture_started_at.utcoffset() is None:
            raise ValueError("execution-quality row clock must be timezone-aware")
        reasons = []
        quote_captured = l1_captured = depth_captured = False
        depth_fully_fillable = False
        spread_bps = depth_slippage_bps = None
        try:
            quote_fetcher(symbol)
            quote_captured = True
        except Exception as exc:
            reasons.append(f"QUOTE_{type(exc).__name__.upper()}")
        try:
            l1 = l1_fetcher(symbol)
            midpoint = (l1.bid_price + l1.ask_price) / 2.0
            if midpoint <= 0 or l1.ask_price < l1.bid_price:
                raise ValueError("invalid L1 geometry")
            spread_bps = (l1.ask_price - l1.bid_price) / midpoint * 10_000.0
            l1_captured = True
        except Exception as exc:
            reasons.append(f"L1_{type(exc).__name__.upper()}")
        try:
            depth = depth_fetcher(symbol, limit=depth_limit)
            buy = depth.estimate(SignalSide.BUY, depth_notional)
            sell = depth.estimate(SignalSide.SELL, depth_notional)
            depth_captured = True
            depth_fully_fillable = buy.fill_fraction == sell.fill_fraction == 1.0
            if depth_fully_fillable:
                depth_slippage_bps = max(buy.slippage_bps, sell.slippage_bps)
            else:
                reasons.append("DEPTH_NOT_FULLY_FILLABLE")
        except Exception as exc:
            reasons.append(f"DEPTH_{type(exc).__name__.upper()}")
        capture_completed_at = utc_clock()
        if capture_completed_at.tzinfo is None or capture_completed_at.utcoffset() is None:
            raise ValueError("execution-quality row clock must be timezone-aware")
        rows.append({
            "symbol": symbol,
            "collection_index": collection_index,
            "capture_started_at": capture_started_at.astimezone(timezone.utc).isoformat(),
            "capture_completed_at": capture_completed_at.astimezone(timezone.utc).isoformat(),
            "quote_captured": quote_captured,
            "l1_captured": l1_captured,
            "depth_captured": depth_captured,
            "depth_fully_fillable": depth_fully_fillable,
            "spread_bps": spread_bps,
            "depth_slippage_bps": depth_slippage_bps,
            "reason_codes": reasons,
        })
    return rows


def _h1_counts(
    path: Path,
    symbols: Sequence[str],
    *,
    start_at: datetime,
    end_at: datetime,
) -> dict[str, tuple[int, int]]:
    first_close = start_at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    first_close = first_close.replace(hour=first_close.hour) + timedelta(hours=1)
    last_close = end_at.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
    expected = max(0, int((last_close - first_close).total_seconds() // 3600) + 1)
    result = {symbol: (0, expected) for symbol in symbols}
    if not path.exists() or expected == 0:
        return result
    observed = {symbol: set() for symbol in symbols}
    with sqlite3.connect(path) as db:
        for symbol, close_time_ms in db.execute("SELECT symbol, close_time_ms FROM closed_h1"):
            close_at = datetime.fromtimestamp((int(close_time_ms) + 1) / 1000, tz=timezone.utc)
            if symbol in observed and first_close <= close_at <= last_close:
                observed[symbol].add(close_at)
    return {symbol: (len(observed[symbol]), expected) for symbol in symbols}


def _raw_samples(path: Path) -> list[dict]:
    return [json.loads(item.read_text(encoding="utf-8")) for item in sorted(path.glob("*/*.json"))]


def _write_coverage_status(
    policy: ExecutionQualityPolicy, now: datetime, symbols: Sequence[str]
) -> None:
    longitudinal = json.loads((ROOT / policy.longitudinal_report_path).read_text(encoding="utf-8"))
    days = longitudinal["window"]["days"]
    raw_samples = _raw_samples(ROOT / policy.raw_directory)
    for sample in raw_samples:
        validate_bucket_sample(sample, symbols=symbols, policy=policy)
    captured = {
        (str(sample.get("utc_day")), str(sample.get("utc_bucket")))
        for sample in raw_samples
    }
    report = bucket_coverage_status(
        now=now,
        window_days=days,
        captured_keys=captured,
        policy=policy,
    )
    _atomic_write(ROOT / policy.coverage_status_path, report)
    expected_keys = expected_execution_bucket_keys(
        now=now, captured_keys=captured, policy=policy
    )
    if expected_keys:
        aggregate = aggregate_execution_quality(
            raw_samples,
            window_days=tuple(day for day, _ in expected_keys),
            symbols=symbols,
            h1_counts=_h1_counts(
                ROOT / policy.h1_database_path,
                symbols,
                start_at=policy.collection_epoch_at,
                end_at=now,
            ),
            policy=policy,
            expected_bucket_keys=expected_keys,
        )
        aggregate["generated_at"] = now.isoformat()
        _atomic_write(ROOT / policy.report_path, aggregate)


def _load_plan(policy: ExecutionQualityPolicy) -> tuple[str, ...]:
    frozen = json.loads((ROOT / policy.plan_lock_path).read_text(encoding="utf-8"))
    if frozen.get("plan_sha256") != policy.source_plan_sha256:
        raise ValueError("frozen plan hash does not match execution-quality policy")
    shards = validate_plan(frozen["plan"])
    symbols = tuple(symbol for _, members in shards for symbol in members)
    if len(symbols) != policy.configured_symbol_count or len(set(symbols)) != len(symbols):
        raise ValueError("frozen execution-quality cohort mismatch")
    return symbols


def run(args: argparse.Namespace) -> int:
    policy = load_execution_quality_policy(ROOT / args.config)
    symbols = _load_plan(policy)
    now = datetime.now(timezone.utc)
    bucket = scheduled_bucket(now, policy)
    if args.smoke_symbols:
        utc_day, utc_bucket, lateness = now.date().isoformat(), "SMOKE", 0.0
        selected = rotated_symbols(symbols, utc_day=utc_day, utc_bucket=utc_bucket)[:args.smoke_symbols]
    else:
        _write_coverage_status(policy, now, symbols)
        if bucket is None:
            raise NoRegisteredBucketDue("OUTSIDE_REGISTERED_UTC_BUCKET")
        utc_day, utc_bucket, lateness = bucket
        selected = rotated_symbols(symbols, utc_day=utc_day, utc_bucket=utc_bucket)
        raw_path = bucket_path(ROOT, policy, utc_day, utc_bucket)
        if raw_path.exists():
            raise BucketAlreadyCaptured("BUCKET_ALREADY_CAPTURED")
    configure_public_request_telemetry(
        ROOT / policy.request_telemetry_path,
        ROOT / policy.resilience_config_path,
        maximum_request_weight_capacity=policy.request_weight_capacity_per_minute,
    )
    deadline_monotonic = monotonic() + policy.maximum_collection_duration_seconds
    started_at = now
    rows = collect_rows(
        selected,
        depth_notional=float(policy.depth_notional_usdt),
        depth_limit=policy.depth_limit,
        deadline_monotonic=deadline_monotonic,
    )
    sample = {
        "schema_version": 1,
        "policy_version": policy.policy_version,
        "source_plan_sha256": policy.source_plan_sha256,
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "started_at": started_at.isoformat(),
        "utc_day": utc_day,
        "utc_bucket": utc_bucket,
        "task_start_lateness_seconds": lateness,
        "configured_symbol_count": len(selected),
        "symbols": rows,
        "request_telemetry": public_request_telemetry_snapshot()["requests"],
        "authority": "OBSERVATION_ONLY",
        "real_order_submission": False,
    }
    if args.smoke_symbols:
        output = ROOT / "artifacts/universe/reliable-altcoin-execution-quality-smoke-latest.json"
        _atomic_write(output, sample)
        return 0
    validate_bucket_sample(sample, symbols=symbols, policy=policy)
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with raw_path.open("x", encoding="utf-8") as handle:
            json.dump(sample, handle, indent=2)
            handle.write("\n")
    except FileExistsError:
        raise RuntimeError("BUCKET_ALREADY_CAPTURED")
    _write_coverage_status(policy, datetime.now(timezone.utc), symbols)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/operations/reliable_altcoin_execution_quality_v1.json")
    parser.add_argument("--smoke-symbols", type=int, default=0)
    args = parser.parse_args(argv)
    if args.smoke_symbols < 0:
        parser.error("--smoke-symbols must be non-negative")
    policy = load_execution_quality_policy(ROOT / args.config)
    status_path = ROOT / policy.status_path
    try:
        result = run(args)
    except (NoRegisteredBucketDue, BucketAlreadyCaptured):
        return 0
    except Exception as exc:
        _atomic_write(status_path, {
            "schema_version": 1, "status": "FAILED",
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "reason": str(exc), "error_type": type(exc).__name__,
            "authority": "OBSERVATION_ONLY", "real_order_submission": False,
        })
        return 1
    _atomic_write(status_path, {
        "schema_version": 1, "status": "SMOKE_COMPLETE" if args.smoke_symbols else "COMPLETE",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "authority": "OBSERVATION_ONLY", "real_order_submission": False,
    })
    return result


if __name__ == "__main__":
    raise SystemExit(main())
