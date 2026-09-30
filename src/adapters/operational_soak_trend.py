"""Read-only trend evaluation for append-only extended-soak attestations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Iterable, Mapping


POLICY_VERSION = "operational-soak-trend-v1"


@dataclass(frozen=True, slots=True)
class SoakTrendPolicy:
    minimum_span_seconds: int
    minimum_samples_per_collector: int
    minimum_same_process_deltas: int
    maximum_attestation_gap_seconds: int
    rss_growth_warning_bytes_per_day: float
    handle_growth_warning_per_day: float
    clock_offset_warning_seconds: float

    def __post_init__(self) -> None:
        if min(
            self.minimum_span_seconds,
            self.minimum_samples_per_collector,
            self.minimum_same_process_deltas,
            self.maximum_attestation_gap_seconds,
        ) <= 0:
            raise ValueError("soak trend count/time thresholds must be positive")
        if min(
            self.rss_growth_warning_bytes_per_day,
            self.handle_growth_warning_per_day,
            self.clock_offset_warning_seconds,
        ) <= 0:
            raise ValueError("soak trend warning thresholds must be positive")


def _utc(value: object) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("attestation timestamp must include UTC offset")
    return parsed.astimezone(timezone.utc)


def load_attestations(path: Path) -> tuple[list[dict[str, Any]], int]:
    samples: list[dict[str, Any]] = []
    invalid = 0
    if not path.exists():
        return samples, invalid
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        try:
            event = json.loads(raw)
            telemetry = (event.get("details") or {}).get(
                "extended_soak_telemetry"
            )
            if event.get("event_type") != "HEALTH_ATTESTATION" or not telemetry:
                continue
            samples.append({
                "occurred_at": _utc(event["occurred_at"]),
                "session_id": str(event["session_id"]),
                "telemetry": telemetry,
            })
        except (KeyError, TypeError, ValueError, json.JSONDecodeError):
            invalid += 1
    samples.sort(key=lambda item: item["occurred_at"])
    return samples, invalid


def _positive_daily_rate(delta: float, seconds: float) -> float:
    return max(0.0, delta) * 86400.0 / seconds if seconds > 0 else 0.0


def evaluate_collector(
    name: str,
    samples: Iterable[Mapping[str, Any]],
    *,
    invalid_line_count: int,
    policy: SoakTrendPolicy,
    now: datetime | None = None,
) -> dict[str, Any]:
    ordered = sorted(samples, key=lambda item: item["occurred_at"])
    reason_codes: list[str] = []
    if invalid_line_count:
        reason_codes.append("INVALID_EVENT_LINES")
    if not ordered:
        return {
            "collector": name,
            "status": "COLLECTING",
            "ready": False,
            "sample_count": 0,
            "invalid_line_count": invalid_line_count,
            "reason_codes": reason_codes + ["NO_SOAK_ATTESTATIONS"],
            "current_healthy": False,
            "current_health_reason_codes": ["NO_SOAK_ATTESTATIONS"],
        }

    first = ordered[0]["occurred_at"]
    last = ordered[-1]["occurred_at"]
    span = max(0.0, (last - first).total_seconds())
    gaps = [
        (current["occurred_at"] - previous["occurred_at"]).total_seconds()
        for previous, current in zip(ordered, ordered[1:])
    ]
    maximum_gap = max(gaps, default=0.0)
    sessions = {str(item["session_id"]) for item in ordered}
    pids = {
        int(item["telemetry"].get("process", {}).get("pid"))
        for item in ordered
        if item["telemetry"].get("process", {}).get("pid") is not None
    }

    same_process_deltas = 0
    counter_regressions = 0
    max_rss_growth_per_day = 0.0
    max_handle_growth_per_day = 0.0
    request_increments = {
        "http_418_count": 0,
        "http_429_count": 0,
        "other_http_error_count": 0,
        "network_retry_count": 0,
        "terminal_failure_count": 0,
    }
    for previous, current in zip(ordered, ordered[1:]):
        before = previous["telemetry"]
        after = current["telemetry"]
        before_process = before.get("process", {})
        after_process = after.get("process", {})
        same_process = (
            before_process.get("pid") is not None
            and before_process.get("pid") == after_process.get("pid")
            and previous["session_id"] == current["session_id"]
        )
        if not same_process:
            continue
        seconds = (current["occurred_at"] - previous["occurred_at"]).total_seconds()
        if seconds <= 0:
            continue
        same_process_deltas += 1
        max_rss_growth_per_day = max(
            max_rss_growth_per_day,
            _positive_daily_rate(
                float(after_process.get("rss_bytes", 0))
                - float(before_process.get("rss_bytes", 0)),
                seconds,
            ),
        )
        max_handle_growth_per_day = max(
            max_handle_growth_per_day,
            _positive_daily_rate(
                float(after_process.get("handle_count", 0))
                - float(before_process.get("handle_count", 0)),
                seconds,
            ),
        )
        before_requests = before.get("requests", {})
        after_requests = after.get("requests", {})
        for field in request_increments:
            if field not in before_requests or field not in after_requests:
                continue
            delta = int(after_requests[field]) - int(before_requests[field])
            if delta < 0:
                counter_regressions += 1
            else:
                request_increments[field] += delta

    telemetry_warning_count = sum(
        item["telemetry"].get("status") == "WARNING" for item in ordered
    )
    clock_offsets = [
        abs(float(item["telemetry"].get("clock", {}).get("offset_seconds")))
        for item in ordered
        if item["telemetry"].get("clock", {}).get("offset_seconds") is not None
    ]
    max_abs_clock_offset = max(clock_offsets, default=None)
    evaluated_at = (now or last).astimezone(timezone.utc)
    latest_age_seconds = max(0.0, (evaluated_at - last).total_seconds())
    latest_telemetry_status = str(
        ordered[-1]["telemetry"].get("status", "UNKNOWN")
    )
    current_health_reason_codes: list[str] = []
    if invalid_line_count:
        current_health_reason_codes.append("INVALID_EVENT_LINES")
    if latest_age_seconds > policy.maximum_attestation_gap_seconds:
        current_health_reason_codes.append("LATEST_ATTESTATION_STALE")
    if latest_telemetry_status == "WARNING":
        current_health_reason_codes.append("LATEST_TELEMETRY_WARNING")
    current_healthy = not current_health_reason_codes

    collection_gates = {
        "minimum_span": span >= policy.minimum_span_seconds,
        "minimum_samples": len(ordered) >= policy.minimum_samples_per_collector,
        "attestation_continuity": maximum_gap <= policy.maximum_attestation_gap_seconds,
        "same_process_deltas": same_process_deltas >= policy.minimum_same_process_deltas,
        "restart_observed": len(sessions) >= 2 or len(pids) >= 2,
    }
    if not collection_gates["minimum_span"]:
        reason_codes.append("MINIMUM_SPAN_INCOMPLETE")
    if not collection_gates["minimum_samples"]:
        reason_codes.append("MINIMUM_SAMPLE_COUNT_INCOMPLETE")
    if not collection_gates["attestation_continuity"]:
        reason_codes.append("ATTESTATION_GAP_EXCEEDED")
    if not collection_gates["same_process_deltas"]:
        reason_codes.append("SAME_PROCESS_TREND_INCOMPLETE")
    if not collection_gates["restart_observed"]:
        reason_codes.append("RESTART_EVIDENCE_INCOMPLETE")

    warning_codes: list[str] = []
    if invalid_line_count or counter_regressions:
        warning_codes.append("INVALID_OR_REGRESSED_EVIDENCE")
    if telemetry_warning_count:
        warning_codes.append("TELEMETRY_WARNING_OBSERVED")
    if max_rss_growth_per_day >= policy.rss_growth_warning_bytes_per_day:
        warning_codes.append("RSS_GROWTH_WARNING")
    if max_handle_growth_per_day >= policy.handle_growth_warning_per_day:
        warning_codes.append("HANDLE_GROWTH_WARNING")
    if (
        max_abs_clock_offset is not None
        and max_abs_clock_offset > policy.clock_offset_warning_seconds
    ):
        warning_codes.append("CLOCK_OFFSET_WARNING")
    if request_increments["http_418_count"]:
        warning_codes.append("HTTP_418_INCREMENT_OBSERVED")
    if request_increments["http_429_count"]:
        warning_codes.append("HTTP_429_INCREMENT_OBSERVED")
    if request_increments["terminal_failure_count"]:
        warning_codes.append("TERMINAL_REQUEST_FAILURE_INCREMENT_OBSERVED")

    ready = all(collection_gates.values()) and not warning_codes
    status = (
        "WARNING"
        if warning_codes
        else "LOCAL_SOAK_READY_OFF_HOST_GAP"
        if ready
        else "COLLECTING"
    )
    return {
        "collector": name,
        "status": status,
        "ready": ready,
        "sample_count": len(ordered),
        "first_at": first.isoformat(),
        "last_at": last.isoformat(),
        "span_seconds": span,
        "maximum_gap_seconds": maximum_gap,
        "session_count": len(sessions),
        "process_count": len(pids),
        "same_process_delta_count": same_process_deltas,
        "invalid_line_count": invalid_line_count,
        "counter_regression_count": counter_regressions,
        "maximum_rss_growth_bytes_per_day": max_rss_growth_per_day,
        "maximum_handle_growth_per_day": max_handle_growth_per_day,
        "maximum_absolute_clock_offset_seconds": max_abs_clock_offset,
        "request_counter_increments": request_increments,
        "telemetry_warning_count": telemetry_warning_count,
        "latest_telemetry_status": latest_telemetry_status,
        "latest_attestation_age_seconds": latest_age_seconds,
        "current_healthy": current_healthy,
        "current_health_reason_codes": current_health_reason_codes,
        "collection_gates": collection_gates,
        "reason_codes": reason_codes + warning_codes,
    }


def build_soak_trend_report(
    sources: Mapping[str, tuple[list[dict[str, Any]], int]],
    *,
    policy: SoakTrendPolicy,
    now: datetime,
) -> dict[str, Any]:
    collectors = {
        name: evaluate_collector(
            name,
            samples,
            invalid_line_count=invalid,
            policy=policy,
            now=now,
        )
        for name, (samples, invalid) in sorted(sources.items())
    }
    statuses = {item["status"] for item in collectors.values()}
    overall = (
        "WARNING"
        if "WARNING" in statuses
        else "LOCAL_SOAK_READY_OFF_HOST_GAP"
        if collectors and all(item["ready"] for item in collectors.values())
        else "COLLECTING"
    )
    return {
        "schema_version": 1,
        "policy_version": POLICY_VERSION,
        "generated_at": now.astimezone(timezone.utc).isoformat(),
        "status": overall,
        "current_healthy": bool(
            collectors and all(item["current_healthy"] for item in collectors.values())
        ),
        "collectors": collectors,
        "off_host_dead_man_ready": False,
        "authority": "READ_ONLY_OBSERVATION_AUDIT",
        "changes_strategy_decisions": False,
        "changes_restart_decisions": False,
        "real_order_submission": False,
    }
