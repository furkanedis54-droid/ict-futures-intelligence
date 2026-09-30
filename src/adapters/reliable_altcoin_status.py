"""Read-only projection of reliable-altcoin discovery operations."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from typing import Any


SOAK_PATH = "artifacts/universe/reliable-altcoin-shard-soak-latest.json"
CENSUS_PATH = "artifacts/universe/reliable-altcoin-longitudinal-latest.json"
COVERAGE_PATH = "artifacts/universe/reliable-altcoin-execution-quality-coverage-status.json"
TASK_PATH = "artifacts/universe/reliable-altcoin-execution-quality-task-status.json"
QUALITY_PATH = "artifacts/universe/reliable-altcoin-execution-quality-latest.json"
POLICY_PATH = "configs/operations/reliable_altcoin_execution_quality_v1.json"
SOAK_POLICY_PATH = "configs/operations/reliable_altcoin_shard_soak_v1.json"
HEALTHY_SOAK_STATUSES = frozenset({"COLLECTING", "LOCAL_SOAK_READY_FOR_REVIEW"})


def _read(root: Path, relative: str) -> dict[str, Any]:
    payload = json.loads((root / relative).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"{relative} must contain an object")
    return payload


def _utc(value: object) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("status timestamp must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _fresh(value: object, *, now: datetime, maximum_age_seconds: int) -> tuple[bool, float]:
    age = max(0.0, (now - _utc(value)).total_seconds())
    return age <= maximum_age_seconds, age


def _reason_counts(rows: object) -> dict[str, int]:
    if not isinstance(rows, list):
        raise ValueError("longitudinal symbols must be a list")
    counts: dict[str, int] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("reason_codes"), list):
            raise ValueError("longitudinal reason attribution is malformed")
        for reason in row["reason_codes"]:
            if not isinstance(reason, str) or not reason:
                raise ValueError("longitudinal reason code must be a non-empty string")
            counts[reason] = counts.get(reason, 0) + 1
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _next_execution_bucket(
    *, current: datetime, epoch: datetime, labels: object,
    start_lateness_seconds: int, collection_duration_seconds: int,
) -> dict[str, Any]:
    if (
        not isinstance(labels, list)
        or not labels
        or start_lateness_seconds <= 0
        or collection_duration_seconds <= 0
    ):
        raise ValueError("execution-quality schedule policy is invalid")
    parsed: list[tuple[int, int, str]] = []
    for label in labels:
        if not isinstance(label, str):
            raise ValueError("execution-quality bucket label is invalid")
        parts = label.split(":")
        if len(parts) != 2:
            raise ValueError("execution-quality bucket label is invalid")
        hour, minute = (int(part) for part in parts)
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError("execution-quality bucket label is invalid")
        parsed.append((hour, minute, label))
    if len(set(parsed)) != len(parsed) or parsed != sorted(parsed):
        raise ValueError("execution-quality buckets must be unique and ordered")

    candidates: list[tuple[datetime, str]] = []
    for day_offset in range(-1, 3):
        day = current.date() + timedelta(days=day_offset)
        for hour, minute, label in parsed:
            scheduled = datetime(
                day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc
            )
            if scheduled >= epoch:
                candidates.append((scheduled, label))
    for scheduled, label in sorted(candidates):
        start_window_closes = scheduled + timedelta(seconds=start_lateness_seconds)
        if current <= start_window_closes:
            hard_completion = start_window_closes + timedelta(
                seconds=collection_duration_seconds
            )
            phase = "UPCOMING" if current < scheduled else "START_WINDOW_OPEN"
            return {
                "phase": phase,
                "utc_bucket": label,
                "scheduled_at": scheduled.isoformat(),
                "start_window_closes_at": start_window_closes.isoformat(),
                "hard_completion_deadline_at": hard_completion.isoformat(),
                "seconds_until_scheduled": max(
                    0.0, (scheduled - current).total_seconds()
                ),
                "projection_is_not_capture_evidence": True,
            }
    raise ValueError("execution-quality next bucket could not be projected")


def read_reliable_altcoin_status(root: Path, *, now: datetime) -> dict[str, Any]:
    """Combine independent artifacts without changing any trading decision."""
    current = now.astimezone(timezone.utc)
    try:
        soak = _read(root, SOAK_PATH)
        census = _read(root, CENSUS_PATH)
        coverage = _read(root, COVERAGE_PATH)
        task = _read(root, TASK_PATH)
        policy = _read(root, POLICY_PATH)
        soak_policy = _read(root, SOAK_POLICY_PATH)
        quality_path = root / QUALITY_PATH
        quality = _read(root, QUALITY_PATH) if quality_path.exists() else None

        if soak.get("authority", {}).get("real_order_submission") is not False:
            raise ValueError("soak authority is unsafe")
        for field in (
            "changes_strategy_decisions",
            "changes_core_100_membership",
            "paper_orders",
            "real_order_submission",
        ):
            if soak_policy.get(field) is not False:
                raise ValueError(f"soak policy authority is unsafe: {field}")
        if census.get("authority", {}).get("real_order_submission") is not False:
            raise ValueError("census authority is unsafe")
        for payload in (coverage, task):
            if payload.get("authority") != "OBSERVATION_ONLY" or payload.get("real_order_submission") is not False:
                raise ValueError("execution-quality authority is unsafe")
        if quality is not None and (
            quality.get("authority") != "OBSERVATION_ONLY"
            or quality.get("real_order_submission") is not False
        ):
            raise ValueError("execution-quality aggregate authority is unsafe")
        scan_position = quality.get("scan_position_diagnostics") if quality else None
        bucket_stability = quality.get("bucket_stability_diagnostics") if quality else None
        if scan_position is not None:
            if not isinstance(scan_position, dict):
                raise ValueError("scan-position diagnostic must be an object")
            if (
                scan_position.get("changes_admission_decisions") is not False
                or scan_position.get("real_order_submission") is not False
            ):
                raise ValueError("scan-position diagnostic authority is unsafe")
        if bucket_stability is not None:
            if not isinstance(bucket_stability, dict):
                raise ValueError("bucket-stability diagnostic must be an object")
            if (
                bucket_stability.get("changes_admission_decisions") is not False
                or bucket_stability.get("real_order_submission") is not False
            ):
                raise ValueError("bucket-stability diagnostic authority is unsafe")
            persistence = bucket_stability.get("provisional_symbol_persistence")
            persistence_counts = (
                tuple(
                    int(persistence.get(name, -1))
                    for name in (
                        "observed_in_every_bucket",
                        "intermittently_observed",
                        "never_observed",
                    )
                )
                if isinstance(persistence, dict)
                else (-1,)
            )
            if min(persistence_counts) < 0 or sum(persistence_counts) != int(
                policy["configured_symbol_count"]
            ):
                raise ValueError("bucket-stability persistence does not reconcile")
            feasibility = bucket_stability.get("execution_gate_feasibility")
            possible = int(
                feasibility.get("current_window_gate_still_possible", -1)
            ) if isinstance(feasibility, dict) else -1
            impossible = int(
                feasibility.get(
                    "current_window_gate_mathematically_impossible", -1
                )
            ) if isinstance(feasibility, dict) else -1
            locked = int(feasibility.get("already_locked_pass", -1)) \
                if isinstance(feasibility, dict) else -1
            budget_histogram = feasibility.get(
                "minimum_remaining_failure_budget_histogram"
            ) if isinstance(feasibility, dict) else None
            histogram_total = (
                sum(int(value) for value in budget_histogram.values())
                if isinstance(budget_histogram, dict)
                else -1
            )
            at_risk = int(feasibility.get("at_risk_symbol_count", -1)) \
                if isinstance(feasibility, dict) else -1
            if (
                min(possible, impossible, locked, at_risk) < 0
                or possible + impossible != int(policy["configured_symbol_count"])
                or locked > possible
                or at_risk > possible
                or histogram_total != int(policy["configured_symbol_count"])
                or feasibility.get("changes_admission_decisions") is not False
                or feasibility.get("real_order_submission") is not False
            ):
                raise ValueError("execution-gate feasibility does not reconcile")

        soak_fresh, soak_age = _fresh(
            soak["generated_at"], now=current, maximum_age_seconds=900
        )
        soak_span_seconds = float(soak["span_seconds"])
        soak_required_seconds = int(soak_policy["minimum_span_seconds"])
        soak_sample_count = int(soak["sample_count"])
        soak_gap_count = int(soak["historical_attestation_gap_count"])
        soak_restart_count = int(soak["historical_process_restart_count"])
        if (
            soak_span_seconds < 0
            or soak_required_seconds <= 0
            or min(soak_sample_count, soak_gap_count, soak_restart_count) < 0
            or bool(soak.get("gates", {}).get("minimum_span"))
            != (soak_span_seconds >= soak_required_seconds)
        ):
            raise ValueError("soak duration evidence does not reconcile")
        soak_remaining_seconds = max(0.0, soak_required_seconds - soak_span_seconds)
        soak_projected_gate_at = _utc(soak["generated_at"]) + timedelta(
            seconds=soak_remaining_seconds
        )
        coverage_fresh, coverage_age = _fresh(
            coverage["observed_at"], now=current, maximum_age_seconds=1800
        )
        task_fresh, task_age = _fresh(
            task["observed_at"], now=current, maximum_age_seconds=86400
        )
        census_day = max(census["window"]["days"])
        census_age_days = (
            current.date() - datetime.fromisoformat(census_day).date()
        ).days
        census_fresh = census_age_days <= 1
        census_reason_counts = _reason_counts(census.get("symbols"))
        pass_day_projection = census.get("liquidity_pass_day_projection")
        if not isinstance(pass_day_projection, dict):
            raise ValueError("liquidity pass-day projection is missing")
        if (
            pass_day_projection.get("changes_admission_decisions") is not False
            or pass_day_projection.get("real_order_submission") is not False
        ):
            raise ValueError("liquidity pass-day projection authority is unsafe")
        possible = int(pass_day_projection.get("current_window_gate_still_possible", -1))
        impossible = int(
            pass_day_projection.get("current_window_gate_mathematically_impossible", -1)
        )
        if min(possible, impossible) < 0 or possible + impossible != int(
            census["counts"].get("non_core_symbols_observed", -1)
        ):
            raise ValueError("liquidity pass-day projection does not reconcile")
        stability = census.get("universe_stability")
        if not isinstance(stability, dict):
            raise ValueError("universe stability report is missing")
        if (
            stability.get("changes_membership_decisions") is not False
            or stability.get("real_order_submission") is not False
        ):
            raise ValueError("universe stability authority is unsafe")
        distinct = int(stability.get("distinct_non_core_symbols", -1))
        present_every_day = int(stability.get("present_every_observed_day", -1))
        intermittent = int(stability.get("intermittently_observed", -1))
        if (
            min(distinct, present_every_day, intermittent) < 0
            or distinct != int(census["counts"].get("non_core_symbols_observed", -1))
            or present_every_day + intermittent != distinct
            or not isinstance(stability.get("transitions"), list)
        ):
            raise ValueError("universe stability report does not reconcile")
        calendar_coverage = census.get("calendar_coverage")
        if not isinstance(calendar_coverage, dict):
            raise ValueError("calendar coverage report is missing")
        if (
            calendar_coverage.get("changes_admission_decisions") is not False
            or calendar_coverage.get("real_order_submission") is not False
            or calendar_coverage.get("missing_days_are_backfilled") is not False
        ):
            raise ValueError("calendar coverage authority is unsafe")
        observed_calendar_days = int(
            calendar_coverage.get("observed_distinct_utc_days", -1)
        )
        calendar_span_days = int(calendar_coverage.get("calendar_span_days", -1))
        missing_day_count = int(calendar_coverage.get("missing_utc_day_count", -1))
        missing_days = calendar_coverage.get("missing_utc_days")
        if (
            min(observed_calendar_days, calendar_span_days, missing_day_count) < 0
            or not isinstance(missing_days, list)
            or missing_day_count != len(missing_days)
            or observed_calendar_days + missing_day_count != calendar_span_days
            or observed_calendar_days != int(census["window"].get("observed_distinct_utc_days", -1))
        ):
            raise ValueError("calendar coverage report does not reconcile")
        epoch = _utc(policy["collection_epoch_at"])
        next_bucket = _next_execution_bucket(
            current=current,
            epoch=epoch,
            labels=policy["utc_buckets"],
            start_lateness_seconds=int(policy["maximum_task_start_lateness_seconds"]),
            collection_duration_seconds=int(policy["maximum_collection_duration_seconds"]),
        )
        quality_due_at = epoch + timedelta(
            seconds=int(policy["maximum_collection_duration_seconds"]) + 300
        )
        quality_overdue = quality is None and current >= quality_due_at
        latest = quality.get("latest_bucket") if quality else None
        latest_degraded = isinstance(latest, dict) and latest.get("status") != "HEALTHY"
        latest_soak = soak.get("latest", {})
        attention = any((
            not soak_fresh,
            not coverage_fresh,
            not census_fresh,
            float(latest_soak.get("symbol_coverage", 0.0)) < 1.0,
            soak.get("status") not in HEALTHY_SOAK_STATUSES,
            coverage.get("status") == "MISSING_BUCKETS_DETECTED",
            task.get("status") == "FAILED",
            quality_overdue,
            latest_degraded,
        ))
        return {
            "schema_version": 1,
            "status": "OPERATIONAL_ATTENTION_REQUIRED" if attention else "COLLECTING",
            "fresh": not attention,
            "soak": {
                "status": soak.get("status"),
                "fresh": soak_fresh,
                "age_seconds": soak_age,
                "configured_symbols": soak.get("configured_symbols"),
                "symbol_coverage": latest_soak.get("symbol_coverage"),
                "message_count": latest_soak.get("message_count"),
                "closed_h1_rows": latest_soak.get("closed_h1_rows"),
                "connection_error_count": soak.get("connection_error_count"),
                "silence_reconnect_count": soak.get("silence_reconnect_count"),
                "sample_count": soak_sample_count,
                "historical_attestation_gap_count": soak_gap_count,
                "historical_process_restart_count": soak_restart_count,
                "span_seconds": soak_span_seconds,
                "required_span_seconds": soak_required_seconds,
                "span_progress": min(
                    soak_span_seconds / soak_required_seconds, 1.0
                ),
                "remaining_span_seconds": soak_remaining_seconds,
                "projected_minimum_span_at": soak_projected_gate_at.isoformat(),
                "projection_is_not_readiness_guarantee": True,
                "gates": soak.get("gates", {}),
            },
            "census": {
                "status": census.get("status"),
                "fresh": census_fresh,
                "age_days": census_age_days,
                "observed_days": census["window"].get("observed_distinct_utc_days"),
                "required_days": census["window"].get("required_distinct_utc_days"),
                "non_core_symbols_observed": census["counts"].get("non_core_symbols_observed"),
                "liquidity_ready": census["counts"].get("liquidity_ready"),
                "execution_quality_pending": census["counts"].get("execution_quality_pending"),
                "admission_ready": census["counts"].get("admission_ready"),
                "reason_counts": census_reason_counts,
                "liquidity_pass_day_projection": pass_day_projection,
                "universe_stability": stability,
                "calendar_coverage": calendar_coverage,
            },
            "execution_quality": {
                "task_status": task.get("status"),
                "task_fresh": task_fresh,
                "task_age_seconds": task_age,
                "coverage_status": coverage.get("status"),
                "coverage_fresh": coverage_fresh,
                "coverage_age_seconds": coverage_age,
                "closed_buckets": coverage.get("closed_bucket_count"),
                "captured_closed_buckets": coverage.get("captured_closed_bucket_count"),
                "missing_closed_buckets": coverage.get("missing_closed_bucket_count"),
                "quality_due_at": quality_due_at.isoformat(),
                "aggregate_present": quality is not None,
                "latest_bucket": latest,
                "scan_position_diagnostics": scan_position,
                "bucket_stability_diagnostics": bucket_stability,
                "next_bucket": next_bucket,
            },
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_strategy_decisions": False,
            "changes_admission_decisions": False,
            "real_order_submission": False,
        }
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {
            "schema_version": 1,
            "status": "REPORT_MISSING_OR_INVALID",
            "fresh": False,
            "reason": type(exc).__name__,
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
            "changes_strategy_decisions": False,
            "changes_admission_decisions": False,
            "real_order_submission": False,
        }
