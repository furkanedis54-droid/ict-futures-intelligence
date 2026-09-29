"""Pure contracts and aggregation for reliable-altcoin execution quality."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from math import ceil, isfinite
from pathlib import Path
from statistics import median
from typing import Any, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class ExecutionQualityPolicy:
    policy_version: str
    source_plan_sha256: str
    configured_symbol_count: int
    utc_buckets: tuple[str, ...]
    collection_epoch_at: datetime
    maximum_task_start_lateness_seconds: int
    maximum_collection_duration_seconds: int
    request_weight_capacity_per_minute: int
    request_weight_per_symbol: int
    depth_limit: int
    depth_notional_usdt: Decimal
    required_window_days: int
    minimum_capture_rate: float
    plan_lock_path: str
    raw_directory: str
    report_path: str
    status_path: str
    coverage_status_path: str
    h1_database_path: str
    longitudinal_report_path: str
    request_telemetry_path: str
    resilience_config_path: str


def _decimal(value: object, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be decimal-compatible") from exc
    if not result.is_finite() or result <= 0:
        raise ValueError(f"{field} must be finite and positive")
    return result


def load_execution_quality_policy(path: Path) -> ExecutionQualityPolicy:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("unsupported execution-quality schema")
    if payload.get("policy_version") != "reliable-altcoin-execution-quality-v1":
        raise ValueError("unsupported execution-quality policy")
    if payload.get("status") != "ACTIVE_OBSERVATION_ONLY":
        raise ValueError("execution-quality collection must remain observation-only")
    forbidden = (
        "changes_core_100_membership", "changes_strategy_decisions",
        "changes_portfolio_decisions", "changes_forward_gates",
        "paper_orders", "real_order_submission",
    )
    if any(payload.get(field) is not False for field in forbidden):
        raise ValueError("execution-quality policy gained forbidden authority")
    buckets = tuple(str(item) for item in payload.get("utc_buckets", ()))
    collection_epoch_at = datetime.fromisoformat(str(payload["collection_epoch_at"]))
    if collection_epoch_at.tzinfo is None or collection_epoch_at.utcoffset() is None:
        raise ValueError("collection_epoch_at must be timezone-aware")
    policy = ExecutionQualityPolicy(
        policy_version=str(payload["policy_version"]),
        source_plan_sha256=str(payload["source_plan_sha256"]),
        configured_symbol_count=int(payload["configured_symbol_count"]),
        utc_buckets=buckets,
        collection_epoch_at=collection_epoch_at.astimezone(timezone.utc),
        maximum_task_start_lateness_seconds=int(payload["maximum_task_start_lateness_seconds"]),
        maximum_collection_duration_seconds=int(payload["maximum_collection_duration_seconds"]),
        request_weight_capacity_per_minute=int(payload["request_weight_capacity_per_minute"]),
        request_weight_per_symbol=int(payload["request_weight_per_symbol"]),
        depth_limit=int(payload["depth_limit"]),
        depth_notional_usdt=_decimal(payload["depth_notional_usdt"], "depth_notional_usdt"),
        required_window_days=int(payload["required_window_days"]),
        minimum_capture_rate=float(payload["minimum_capture_rate"]),
        plan_lock_path=str(payload["plan_lock_path"]),
        raw_directory=str(payload["raw_directory"]),
        report_path=str(payload["report_path"]),
        status_path=str(payload["status_path"]),
        coverage_status_path=str(payload["coverage_status_path"]),
        h1_database_path=str(payload["h1_database_path"]),
        longitudinal_report_path=str(payload["longitudinal_report_path"]),
        request_telemetry_path=str(payload["request_telemetry_path"]),
        resilience_config_path=str(payload["resilience_config_path"]),
    )
    if not policy.source_plan_sha256 or len(policy.source_plan_sha256) != 64:
        raise ValueError("source plan hash must be SHA-256")
    if policy.configured_symbol_count <= 0 or policy.required_window_days <= 0:
        raise ValueError("symbol and day counts must be positive")
    if not buckets or len(set(buckets)) != len(buckets):
        raise ValueError("UTC buckets must be non-empty and unique")
    for bucket in buckets:
        hour, minute = (int(part) for part in bucket.split(":"))
        if not 0 <= hour <= 23 or not 0 <= minute <= 59:
            raise ValueError("UTC bucket must be HH:MM")
    if policy.collection_epoch_at.strftime("%H:%M") not in buckets:
        raise ValueError("collection epoch must align with a registered UTC bucket")
    if min(
        policy.maximum_task_start_lateness_seconds,
        policy.maximum_collection_duration_seconds,
        policy.request_weight_capacity_per_minute,
        policy.request_weight_per_symbol,
    ) <= 0:
        raise ValueError("execution-quality timing and budgets must be positive")
    if policy.request_weight_per_symbol > policy.request_weight_capacity_per_minute:
        raise ValueError("one symbol must fit inside the request budget")
    if policy.depth_limit not in {5, 10, 20}:
        raise ValueError("unsupported depth limit")
    if not 0 < policy.minimum_capture_rate <= 1:
        raise ValueError("minimum capture rate must be in (0, 1]")
    paths = (
        policy.plan_lock_path, policy.raw_directory, policy.report_path,
        policy.status_path, policy.coverage_status_path, policy.h1_database_path,
        policy.longitudinal_report_path, policy.request_telemetry_path,
        policy.resilience_config_path,
    )
    if any(not value or Path(value).is_absolute() for value in paths):
        raise ValueError("execution-quality paths must be non-empty and relative")
    return policy


def bucket_coverage_status(
    *,
    now: datetime,
    window_days: Sequence[str],
    captured_keys: set[tuple[str, str]],
    policy: ExecutionQualityPolicy,
) -> dict[str, Any]:
    """Report closed registered buckets without synthesizing missing evidence."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("coverage time must be timezone-aware")
    current = now.astimezone(timezone.utc)
    expected: list[tuple[str, str]] = []
    for day in sorted(set(str(value) for value in window_days)):
        for bucket in policy.utc_buckets:
            start = datetime.fromisoformat(f"{day}T{bucket}:00+00:00")
            if (
                start >= policy.collection_epoch_at
                and start.timestamp() + policy.maximum_task_start_lateness_seconds <= current.timestamp()
            ):
                expected.append((day, bucket))
    expected_set = set(expected)
    captured = sorted(expected_set & captured_keys)
    missing = sorted(expected_set - captured_keys)
    return {
        "schema_version": 1,
        "policy_version": policy.policy_version,
        "status": "MISSING_BUCKETS_DETECTED" if missing else "COMPLETE_TO_CLOSED_WINDOW",
        "observed_at": current.isoformat(),
        "closed_bucket_count": len(expected),
        "captured_closed_bucket_count": len(captured),
        "missing_closed_bucket_count": len(missing),
        "missing_closed_buckets": [
            {"utc_day": day, "utc_bucket": bucket} for day, bucket in missing
        ],
        "missing_days_are_backfilled": False,
        "authority": "OBSERVATION_ONLY",
        "changes_admission_decisions": False,
        "real_order_submission": False,
    }


def expected_execution_bucket_keys(
    *,
    now: datetime,
    captured_keys: set[tuple[str, str]],
    policy: ExecutionQualityPolicy,
) -> tuple[tuple[str, str], ...]:
    """Return at most the first frozen 56 epoch-bound registered buckets."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("expected-bucket time must be timezone-aware")
    current = now.astimezone(timezone.utc)
    limit = policy.required_window_days * len(policy.utc_buckets)
    keys: list[tuple[str, str]] = []
    day = policy.collection_epoch_at.date()
    while day <= current.date() and len(keys) < limit:
        for bucket in policy.utc_buckets:
            start = datetime.fromisoformat(f"{day.isoformat()}T{bucket}:00+00:00")
            key = (day.isoformat(), bucket)
            if start < policy.collection_epoch_at:
                continue
            closed = (
                start.timestamp() + policy.maximum_task_start_lateness_seconds
                <= current.timestamp()
            )
            if closed or key in captured_keys:
                keys.append(key)
                if len(keys) == limit:
                    break
        day = day.fromordinal(day.toordinal() + 1)
    return tuple(keys)


def nearest_rank(values: Sequence[float], fraction: float) -> float:
    if not values or not 0 < fraction <= 1:
        raise ValueError("nearest-rank inputs are invalid")
    ordered = sorted(float(value) for value in values)
    return ordered[max(0, ceil(fraction * len(ordered)) - 1)]


def validate_bucket_sample(
    sample: Mapping[str, Any],
    *,
    symbols: Sequence[str],
    policy: ExecutionQualityPolicy,
) -> None:
    """Reject malformed, authority-unsafe, or internally inconsistent buckets."""
    if sample.get("schema_version") != 1 or sample.get("policy_version") != policy.policy_version:
        raise ValueError("execution-quality sample contract mismatch")
    if sample.get("source_plan_sha256") != policy.source_plan_sha256:
        raise ValueError("execution-quality sample plan mismatch")
    if sample.get("authority") != "OBSERVATION_ONLY" or sample.get("real_order_submission") is not False:
        raise ValueError("execution-quality sample gained forbidden authority")
    observed_at = datetime.fromisoformat(str(sample.get("observed_at")))
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("execution-quality observed_at must be aware")
    started_at = datetime.fromisoformat(str(sample.get("started_at")))
    if started_at.tzinfo is None or started_at.utcoffset() is None:
        raise ValueError("execution-quality started_at must be aware")
    if observed_at < started_at:
        raise ValueError("execution-quality observed_at precedes started_at")
    bucket = str(sample.get("utc_bucket"))
    if bucket not in policy.utc_buckets:
        raise ValueError("execution-quality sample uses an unknown bucket")
    utc_day = str(sample.get("utc_day"))
    bucket_start = datetime.fromisoformat(f"{utc_day}T{bucket}:00+00:00")
    actual_lateness = (started_at.astimezone(timezone.utc) - bucket_start).total_seconds()
    lateness = float(sample.get("task_start_lateness_seconds", -1))
    if not isfinite(lateness) or not 0 <= lateness < policy.maximum_task_start_lateness_seconds:
        raise ValueError("execution-quality sample started outside its bucket")
    if abs(actual_lateness - lateness) > 0.001:
        raise ValueError("execution-quality bucket timing is inconsistent")
    expected = tuple(str(symbol).strip().upper() for symbol in symbols)
    if int(sample.get("configured_symbol_count", -1)) != len(expected):
        raise ValueError("execution-quality configured symbol count mismatch")
    rows = sample.get("symbols")
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError("execution-quality sample must attribute every symbol")
    seen: set[str] = set()
    collection_indexes: set[int] = set()
    for row in rows:
        symbol = str(row.get("symbol", "")).strip().upper()
        if symbol not in expected or symbol in seen:
            raise ValueError("sample contains unexpected or duplicate symbol")
        seen.add(symbol)
        collection_index = int(row.get("collection_index", -1))
        if collection_index < 0 or collection_index in collection_indexes:
            raise ValueError("collection indexes must be unique and non-negative")
        collection_indexes.add(collection_index)
        row_started = datetime.fromisoformat(str(row.get("capture_started_at")))
        row_completed = datetime.fromisoformat(str(row.get("capture_completed_at")))
        if (
            row_started.tzinfo is None
            or row_started.utcoffset() is None
            or row_completed.tzinfo is None
            or row_completed.utcoffset() is None
        ):
            raise ValueError("row capture timestamps must be aware")
        if not started_at <= row_started <= row_completed <= observed_at:
            raise ValueError("row capture timestamps are outside sample bounds")
        flags = tuple(
            row.get(field)
            for field in (
                "quote_captured", "l1_captured", "depth_captured",
                "depth_fully_fillable",
            )
        )
        if any(type(value) is not bool for value in flags):
            raise ValueError("capture flags must be booleans")
        _, l1_captured, depth_captured, fully_fillable = flags
        spread = row.get("spread_bps")
        slippage = row.get("depth_slippage_bps")
        if l1_captured != (spread is not None):
            raise ValueError("spread presence must match L1 capture")
        if spread is not None and (not isfinite(float(spread)) or float(spread) < 0):
            raise ValueError("spread must be finite and non-negative")
        if fully_fillable and not depth_captured:
            raise ValueError("full fillability requires a depth capture")
        if fully_fillable != (slippage is not None):
            raise ValueError("slippage presence must match full fillability")
        if slippage is not None and (not isfinite(float(slippage)) or float(slippage) < 0):
            raise ValueError("slippage must be finite and non-negative")
        if not isinstance(row.get("reason_codes"), list):
            raise ValueError("reason_codes must be a list")
    if seen != set(expected):
        raise ValueError("execution-quality symbol set mismatch")
    if collection_indexes != set(range(len(expected))):
        raise ValueError("collection indexes must be contiguous")
    ordered_rows = sorted(rows, key=lambda row: int(row["collection_index"]))
    for previous, current_row in zip(ordered_rows, ordered_rows[1:]):
        previous_end = datetime.fromisoformat(str(previous["capture_completed_at"]))
        current_start = datetime.fromisoformat(str(current_row["capture_started_at"]))
        if current_start < previous_end:
            raise ValueError("serial row capture timestamps overlap")
    requests = sample.get("request_telemetry")
    budget = requests.get("rate_budget") if isinstance(requests, Mapping) else None
    if not isinstance(budget, Mapping) or budget.get("status") != "CONFIGURED":
        raise ValueError("execution-quality request budget telemetry is missing")
    capacity = int(budget.get("capacity", 0))
    if not 0 < capacity <= policy.request_weight_capacity_per_minute:
        raise ValueError("execution-quality request budget exceeded policy")


def summarize_bucket_sample(
    sample: Mapping[str, Any],
    *,
    symbols: Sequence[str],
    policy: ExecutionQualityPolicy,
) -> dict[str, Any]:
    """Create a read-only health summary for one already validated bucket."""
    validate_bucket_sample(sample, symbols=symbols, policy=policy)
    rows = sample["symbols"]
    total = len(rows)
    counts = {
        "quote": sum(row["quote_captured"] for row in rows),
        "l1": sum(row["l1_captured"] for row in rows),
        "depth": sum(row["depth_captured"] for row in rows),
        "depth_full_fill": sum(row["depth_fully_fillable"] for row in rows),
    }
    rates = {name: count / total for name, count in counts.items()}
    reason_counts: dict[str, int] = {}
    for row in rows:
        for reason in row["reason_codes"]:
            reason_counts[str(reason)] = reason_counts.get(str(reason), 0) + 1
    requests = sample["request_telemetry"]
    started_at = datetime.fromisoformat(str(sample["started_at"]))
    observed_at = datetime.fromisoformat(str(sample["observed_at"]))
    row_starts = [datetime.fromisoformat(str(row["capture_started_at"])) for row in rows]
    row_ends = [datetime.fromisoformat(str(row["capture_completed_at"])) for row in rows]
    row_durations = [
        (completed - started).total_seconds()
        for started, completed in zip(row_starts, row_ends, strict=True)
    ]
    request_failures = sum(
        int(requests.get(field, 0))
        for field in (
            "http_418_count", "http_429_count", "other_http_error_count",
            "network_error_count", "response_parse_failure_count",
            "circuit_rejection_count", "terminal_failure_count",
        )
    )
    capture_healthy = all(
        rates[name] >= policy.minimum_capture_rate
        for name in ("quote", "l1", "depth")
    )
    return {
        "status": "HEALTHY" if capture_healthy and request_failures == 0 else "DEGRADED",
        "utc_day": sample["utc_day"],
        "utc_bucket": sample["utc_bucket"],
        "started_at": sample["started_at"],
        "observed_at": sample["observed_at"],
        "duration_seconds": (observed_at - started_at).total_seconds(),
        "first_symbol_capture_at": min(row_starts).isoformat(),
        "last_symbol_capture_at": max(row_ends).isoformat(),
        "symbol_capture_span_seconds": (max(row_ends) - min(row_starts)).total_seconds(),
        "maximum_symbol_capture_duration_seconds": max(row_durations),
        "configured_symbol_count": total,
        "capture_counts": counts,
        "capture_rates": rates,
        "reason_counts": dict(sorted(reason_counts.items())),
        "request_health": {
            "attempt_count": int(requests.get("attempt_count", 0)),
            "success_count": int(requests.get("success_count", 0)),
            "failure_event_count": request_failures,
            "budget_capacity": int(requests["rate_budget"]["capacity"]),
            "budget_wait_count": int(requests["rate_budget"].get("budget_wait_count", 0)),
            "budget_wait_seconds": float(requests["rate_budget"].get("budget_wait_seconds", 0.0)),
        },
        "authority": "OBSERVATION_ONLY",
        "changes_admission_decisions": False,
        "real_order_submission": False,
    }


def summarize_scan_position_diagnostics(
    samples: Sequence[Mapping[str, Any]],
    *,
    symbols: Sequence[str],
    policy: ExecutionQualityPolicy,
) -> dict[str, Any]:
    """Describe serial-scan position exposure without making an admission decision."""
    configured = tuple(str(symbol).strip().upper() for symbol in symbols)
    if len(configured) != policy.configured_symbol_count or len(set(configured)) != len(configured):
        raise ValueError("scan-position symbols do not match the frozen count")
    labels = ("EARLY", "MIDDLE", "LATE")
    cohorts: dict[str, list[Mapping[str, Any]]] = {label: [] for label in labels}
    symbol_exposures: dict[str, set[str]] = {symbol: set() for symbol in configured}
    sample_keys: set[tuple[str, str]] = set()
    for sample in samples:
        validate_bucket_sample(sample, symbols=configured, policy=policy)
        key = (str(sample["utc_day"]), str(sample["utc_bucket"]))
        if key in sample_keys:
            raise ValueError("scan-position samples contain a duplicate UTC bucket")
        sample_keys.add(key)
        for row in sample["symbols"]:
            index = int(row["collection_index"])
            label = labels[min(2, index * len(labels) // len(configured))]
            cohorts[label].append(row)
            symbol_exposures[str(row["symbol"]).strip().upper()].add(label)

    cohort_reports: dict[str, dict[str, Any]] = {}
    full_fill_rates: list[float] = []
    for label in labels:
        rows = cohorts[label]
        spreads = [
            float(row["spread_bps"])
            for row in rows
            if row.get("l1_captured") is True and row.get("spread_bps") is not None
        ]
        slippages = [
            float(row["depth_slippage_bps"])
            for row in rows
            if row.get("depth_fully_fillable") is True
            and row.get("depth_slippage_bps") is not None
        ]
        durations = [
            (
                datetime.fromisoformat(str(row["capture_completed_at"]))
                - datetime.fromisoformat(str(row["capture_started_at"]))
            ).total_seconds()
            for row in rows
        ]
        denominator = len(rows)
        full_fill_rate = (
            sum(row.get("depth_fully_fillable") is True for row in rows) / denominator
            if denominator else 0.0
        )
        full_fill_rates.append(full_fill_rate)
        report: dict[str, Any] = {
            "row_count": denominator,
            "quote_capture_rate": (
                sum(row.get("quote_captured") is True for row in rows) / denominator
                if denominator else 0.0
            ),
            "l1_capture_rate": (
                sum(row.get("l1_captured") is True for row in rows) / denominator
                if denominator else 0.0
            ),
            "depth_capture_rate": (
                sum(row.get("depth_captured") is True for row in rows) / denominator
                if denominator else 0.0
            ),
            "depth_full_fill_rate": full_fill_rate,
        }
        if spreads:
            report["median_spread_bps"] = median(spreads)
            report["p90_spread_bps"] = nearest_rank(spreads, 0.9)
        if slippages:
            report["median_depth_slippage_bps"] = median(slippages)
            report["p90_depth_slippage_bps"] = nearest_rank(slippages, 0.9)
        if durations:
            report["median_capture_duration_seconds"] = median(durations)
            report["maximum_capture_duration_seconds"] = max(durations)
        cohort_reports[label] = report

    target_bucket_count = policy.required_window_days * len(policy.utc_buckets)
    all_positions_count = sum(
        len(exposures) == len(labels) for exposures in symbol_exposures.values()
    )
    ready = len(samples) >= target_bucket_count and all_positions_count == len(configured)
    return {
        "status": "READY_FOR_REVIEW" if ready else "COLLECTING",
        "method": "EQUAL_THIRDS_BY_COLLECTION_INDEX",
        "observed_bucket_count": len(samples),
        "required_bucket_count": target_bucket_count,
        "cohorts": cohort_reports,
        "depth_full_fill_rate_range": (
            max(full_fill_rates) - min(full_fill_rates) if full_fill_rates else 0.0
        ),
        "symbols_seen_in_all_position_cohorts": all_positions_count,
        "configured_symbol_count": len(configured),
        "confounding_status": (
            "ROTATION_EXPOSURE_COMPLETE" if ready else "SYMBOL_AND_SCAN_POSITION_NOT_YET_SEPARABLE"
        ),
        "changes_admission_decisions": False,
        "real_order_submission": False,
    }


def summarize_bucket_stability_diagnostics(
    samples: Sequence[Mapping[str, Any]],
    *,
    symbols: Sequence[str],
    policy: ExecutionQualityPolicy,
    expected_bucket_count: int | None = None,
) -> dict[str, Any]:
    """Describe bucket-to-bucket fillability changes without selecting symbols."""
    configured = tuple(str(symbol).strip().upper() for symbol in symbols)
    if len(configured) != policy.configured_symbol_count or len(set(configured)) != len(configured):
        raise ValueError("bucket-stability symbols do not match the frozen count")
    indexed: dict[tuple[str, str], Mapping[str, Any]] = {}
    series: list[dict[str, Any]] = []
    for sample in samples:
        validate_bucket_sample(sample, symbols=configured, policy=policy)
        key = (str(sample["utc_day"]), str(sample["utc_bucket"]))
        if key in indexed:
            raise ValueError("bucket-stability samples contain a duplicate UTC bucket")
        indexed[key] = sample
    ordered = [indexed[key] for key in sorted(indexed)]
    for sample in ordered:
        rows = sample["symbols"]
        fill_count = sum(row.get("depth_fully_fillable") is True for row in rows)
        series.append({
            "utc_day": sample["utc_day"],
            "utc_bucket": sample["utc_bucket"],
            "depth_full_fill_count": fill_count,
            "depth_full_fill_rate": fill_count / len(configured),
        })
    target = policy.required_window_days * len(policy.utc_buckets)
    elapsed_bucket_count = (
        len(ordered) if expected_bucket_count is None else int(expected_bucket_count)
    )
    if not len(ordered) <= elapsed_bucket_count <= target:
        raise ValueError("bucket-stability elapsed bucket count is invalid")
    remaining_bucket_count = target - elapsed_bucket_count
    required_passing_bucket_count = ceil(policy.minimum_capture_rate * target)
    transitions = None
    latest_change = None
    fillable_observation_counts = {symbol: 0 for symbol in configured}
    for sample in ordered:
        for row in sample["symbols"]:
            symbol = str(row["symbol"]).strip().upper()
            if row.get("depth_fully_fillable") is True:
                fillable_observation_counts[symbol] += 1
    persistence = {
        "observed_in_every_bucket": sum(
            count == len(ordered) and bool(ordered)
            for count in fillable_observation_counts.values()
        ),
        "intermittently_observed": sum(
            0 < count < len(ordered)
            for count in fillable_observation_counts.values()
        ),
        "never_observed": sum(
            count == 0 for count in fillable_observation_counts.values()
        ),
    }
    if sum(persistence.values()) != len(configured):
        raise ValueError("bucket-stability persistence does not reconcile")
    gate_fields = (
        "quote_captured",
        "l1_captured",
        "depth_captured",
        "depth_fully_fillable",
    )
    success_counts = {
        symbol: {field: 0 for field in gate_fields} for symbol in configured
    }
    for sample in ordered:
        for row in sample["symbols"]:
            symbol = str(row["symbol"]).strip().upper()
            for field in gate_fields:
                if row.get(field) is True:
                    success_counts[symbol][field] += 1
    impossible_symbols = sorted(
        symbol
        for symbol in configured
        if any(
            success_counts[symbol][field] + remaining_bucket_count
            < required_passing_bucket_count
            for field in gate_fields
        )
    )
    locked_pass_symbols = sorted(
        symbol
        for symbol in configured
        if all(
            success_counts[symbol][field] >= required_passing_bucket_count
            for field in gate_fields
        )
    )
    maximum_allowed_failures = target - required_passing_bucket_count
    minimum_failure_budgets: dict[str, int] = {}
    impossible_by_gate: dict[str, list[str]] = {
        field: [] for field in gate_fields
    }
    for symbol in configured:
        budgets = {
            field: maximum_allowed_failures
            - (elapsed_bucket_count - success_counts[symbol][field])
            for field in gate_fields
        }
        minimum_failure_budgets[symbol] = min(budgets.values())
        for field, budget in budgets.items():
            if budget < 0:
                impossible_by_gate[field].append(symbol)
    budget_histogram: dict[str, int] = {}
    for budget in minimum_failure_budgets.values():
        key = str(budget)
        budget_histogram[key] = budget_histogram.get(key, 0) + 1
    at_risk_symbols = sorted(
        symbol
        for symbol, budget in minimum_failure_budgets.items()
        if 0 <= budget <= 1
    )
    if len(ordered) >= 2:
        previous = {
            str(row["symbol"]).strip().upper(): row.get("depth_fully_fillable") is True
            for row in ordered[-2]["symbols"]
        }
        latest = {
            str(row["symbol"]).strip().upper(): row.get("depth_fully_fillable") is True
            for row in ordered[-1]["symbols"]
        }
        transitions = {
            "persistently_fillable": sum(previous[symbol] and latest[symbol] for symbol in configured),
            "became_fillable": sum(not previous[symbol] and latest[symbol] for symbol in configured),
            "became_unfillable": sum(previous[symbol] and not latest[symbol] for symbol in configured),
            "persistently_unfillable": sum(not previous[symbol] and not latest[symbol] for symbol in configured),
        }
        if sum(transitions.values()) != len(configured):
            raise ValueError("bucket-stability transitions do not reconcile")
        latest_change = (
            series[-1]["depth_full_fill_rate"]
            - series[-2]["depth_full_fill_rate"]
        )
    rates = [row["depth_full_fill_rate"] for row in series]
    return {
        "status": "READY_FOR_REVIEW" if len(ordered) >= target else "COLLECTING",
        "observed_bucket_count": len(ordered),
        "required_bucket_count": target,
        "series": series,
        "minimum_depth_full_fill_rate": min(rates) if rates else None,
        "maximum_depth_full_fill_rate": max(rates) if rates else None,
        "depth_full_fill_rate_range": max(rates) - min(rates) if rates else None,
        "latest_rate_change": latest_change,
        "latest_symbol_transitions": transitions,
        "provisional_symbol_persistence": persistence,
        "execution_gate_feasibility": {
            "status": "COMPLETE" if elapsed_bucket_count == target else "PROVISIONAL",
            "minimum_capture_rate": policy.minimum_capture_rate,
            "required_passing_bucket_count": required_passing_bucket_count,
            "elapsed_bucket_count": elapsed_bucket_count,
            "remaining_bucket_count": remaining_bucket_count,
            "current_window_gate_still_possible": (
                len(configured) - len(impossible_symbols)
            ),
            "current_window_gate_mathematically_impossible": len(impossible_symbols),
            "already_locked_pass": len(locked_pass_symbols),
            "mathematically_impossible_symbols": impossible_symbols,
            "already_locked_pass_symbols": locked_pass_symbols,
            "maximum_allowed_failures": maximum_allowed_failures,
            "minimum_remaining_failure_budget_histogram": dict(
                sorted(budget_histogram.items(), key=lambda item: int(item[0]))
            ),
            "at_risk_symbol_count": len(at_risk_symbols),
            "at_risk_symbols": at_risk_symbols,
            "mathematically_impossible_by_gate": {
                field: sorted(members)
                for field, members in impossible_by_gate.items()
            },
            "does_not_predict_future_fillability": True,
            "changes_admission_decisions": False,
            "real_order_submission": False,
        },
        "does_not_establish_symbol_reliability": True,
        "changes_admission_decisions": False,
        "real_order_submission": False,
    }


def aggregate_execution_quality(
    samples: Sequence[Mapping[str, Any]],
    *,
    window_days: Sequence[str],
    symbols: Sequence[str],
    h1_counts: Mapping[str, tuple[int, int]],
    policy: ExecutionQualityPolicy,
    expected_bucket_keys: Sequence[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Aggregate immutable bucket samples; absent buckets remain failed attempts."""
    days = tuple(sorted(set(str(day) for day in window_days)))
    if len(days) > policy.required_window_days:
        days = days[-policy.required_window_days:]
    configured = tuple(str(symbol).strip().upper() for symbol in symbols)
    if len(configured) != policy.configured_symbol_count or len(set(configured)) != len(configured):
        raise ValueError("execution-quality symbols do not match the frozen count")
    expected_keys = (
        tuple((str(day), str(bucket)) for day, bucket in expected_bucket_keys)
        if expected_bucket_keys is not None
        else tuple((day, bucket) for day in days for bucket in policy.utc_buckets)
    )
    if len(set(expected_keys)) != len(expected_keys):
        raise ValueError("expected execution-quality buckets must be unique")
    if any(bucket not in policy.utc_buckets for _, bucket in expected_keys):
        raise ValueError("expected execution-quality bucket is unknown")
    expected_key_set = set(expected_keys)
    expected = len(expected_keys)
    indexed: dict[tuple[str, str], Mapping[str, Any]] = {}
    for sample in samples:
        day, bucket = str(sample.get("utc_day")), str(sample.get("utc_bucket"))
        if (day, bucket) not in expected_key_set:
            continue
        validate_bucket_sample(sample, symbols=configured, policy=policy)
        key = (day, bucket)
        if key in indexed:
            raise ValueError("duplicate execution-quality UTC bucket")
        indexed[key] = sample

    rows_by_symbol: dict[str, list[Mapping[str, Any]]] = {symbol: [] for symbol in configured}
    observed_days: dict[str, set[str]] = {symbol: set() for symbol in configured}
    for (day, _), sample in indexed.items():
        rows = sample.get("symbols")
        if not isinstance(rows, list):
            raise ValueError("execution-quality sample symbols must be a list")
        seen: set[str] = set()
        for row in rows:
            symbol = str(row.get("symbol", "")).strip().upper()
            if symbol not in rows_by_symbol or symbol in seen:
                raise ValueError("sample contains unexpected or duplicate symbol")
            seen.add(symbol)
            rows_by_symbol[symbol].append(row)
            observed_days[symbol].add(day)
        if seen != set(configured):
            raise ValueError("every bucket must attribute every configured symbol")

    result: dict[str, dict[str, Any]] = {}
    for symbol in configured:
        rows = rows_by_symbol[symbol]
        denominator = expected or 1
        spreads = [float(row["spread_bps"]) for row in rows if row.get("l1_captured") is True and row.get("spread_bps") is not None]
        slippages = [float(row["depth_slippage_bps"]) for row in rows if row.get("depth_fully_fillable") is True and row.get("depth_slippage_bps") is not None]
        observed_h1, expected_h1 = h1_counts.get(symbol, (0, 0))
        metrics: dict[str, Any] = {
            "observed_days": len(observed_days[symbol]),
            "expected_bucket_samples": expected,
            "observed_bucket_samples": len(rows),
            "h1_completeness": observed_h1 / expected_h1 if expected_h1 > 0 else 0.0,
            "quote_capture_rate": sum(row.get("quote_captured") is True for row in rows) / denominator,
            "l1_capture_rate": sum(row.get("l1_captured") is True for row in rows) / denominator,
            "depth_capture_rate": sum(row.get("depth_captured") is True for row in rows) / denominator,
            "depth_full_fill_rate": sum(row.get("depth_fully_fillable") is True for row in rows) / denominator,
            "depth_notional_usdt": format(policy.depth_notional_usdt, "f"),
        }
        if spreads:
            metrics["median_spread_bps"] = median(spreads)
            metrics["p90_spread_bps"] = nearest_rank(spreads, 0.9)
        if slippages:
            metrics["p90_depth_slippage_bps"] = nearest_rank(slippages, 0.9)
        result[symbol] = metrics
    latest_bucket = None
    if indexed:
        latest_bucket = summarize_bucket_sample(
            indexed[max(indexed)], symbols=configured, policy=policy
        )
    return {
        "schema_version": 1,
        "policy_version": policy.policy_version,
        "authority": "OBSERVATION_ONLY",
        "window_days": sorted({day for day, _ in expected_keys}),
        "expected_bucket_keys": [
            {"utc_day": day, "utc_bucket": bucket}
            for day, bucket in expected_keys
        ],
        "expected_bucket_samples_per_symbol": expected,
        "observed_bucket_count": len(indexed),
        "latest_bucket": latest_bucket,
        "scan_position_diagnostics": summarize_scan_position_diagnostics(
            tuple(indexed[key] for key in sorted(indexed)),
            symbols=configured,
            policy=policy,
        ),
        "bucket_stability_diagnostics": summarize_bucket_stability_diagnostics(
            tuple(indexed[key] for key in sorted(indexed)),
            symbols=configured,
            policy=policy,
            expected_bucket_count=expected,
        ),
        "symbols": result,
        "real_order_submission": False,
    }
