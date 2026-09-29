"""Pure validation and evaluation for the discovery-shard soak."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Mapping, Sequence


@dataclass(frozen=True, slots=True)
class ShardSoakPolicy:
    minimum_span_seconds: int
    attestation_interval_seconds: int
    symbol_stale_after_seconds: int
    minimum_symbol_coverage: float
    maximum_attestation_gap_seconds: int
    maximum_rss_growth_bytes_per_day: float
    maximum_handle_growth_per_day: float
    reconnect_backoff_seconds: int
    maximum_reconnect_backoff_seconds: int
    stream_silence_reconnect_seconds: int


def load_shard_soak_policy(path: Path) -> tuple[ShardSoakPolicy, dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or payload.get("policy_version") != "reliable-altcoin-shard-soak-v1":
        raise ValueError("unsupported shard-soak policy")
    if payload.get("status") != "ACTIVE_OBSERVATION_ONLY":
        raise ValueError("shard soak must be observation-only")
    for field in ("changes_strategy_decisions", "changes_core_100_membership", "paper_orders", "real_order_submission"):
        if payload.get(field) is not False:
            raise ValueError("shard-soak policy gained forbidden authority")
    policy = ShardSoakPolicy(
        minimum_span_seconds=int(payload["minimum_span_seconds"]),
        attestation_interval_seconds=int(payload["attestation_interval_seconds"]),
        symbol_stale_after_seconds=int(payload["symbol_stale_after_seconds"]),
        minimum_symbol_coverage=float(payload["minimum_symbol_coverage"]),
        maximum_attestation_gap_seconds=int(payload["maximum_attestation_gap_seconds"]),
        maximum_rss_growth_bytes_per_day=float(payload["maximum_rss_growth_bytes_per_day"]),
        maximum_handle_growth_per_day=float(payload["maximum_handle_growth_per_day"]),
        reconnect_backoff_seconds=int(payload["reconnect_backoff_seconds"]),
        maximum_reconnect_backoff_seconds=int(payload["maximum_reconnect_backoff_seconds"]),
        stream_silence_reconnect_seconds=int(payload["stream_silence_reconnect_seconds"]),
    )
    validate_shard_soak_policy(policy)
    return policy, payload


def validate_shard_soak_policy(policy: ShardSoakPolicy) -> None:
    """Validate timing and resource thresholds without performing I/O."""
    if min(policy.minimum_span_seconds, policy.attestation_interval_seconds, policy.symbol_stale_after_seconds, policy.maximum_attestation_gap_seconds, policy.reconnect_backoff_seconds, policy.stream_silence_reconnect_seconds) <= 0:
        raise ValueError("shard-soak thresholds must be positive")
    if not 0 < policy.minimum_symbol_coverage <= 1 or policy.maximum_reconnect_backoff_seconds < policy.reconnect_backoff_seconds:
        raise ValueError("invalid shard-soak coverage/backoff")
    if policy.stream_silence_reconnect_seconds >= policy.symbol_stale_after_seconds:
        raise ValueError("stream silence reconnect must precede symbol staleness")


def stream_silence_requires_reconnect(*, last_message_monotonic: float, now_monotonic: float, threshold_seconds: float) -> bool:
    """Return whether a connected stream has been silent beyond its policy limit."""
    if threshold_seconds <= 0:
        raise ValueError("stream silence threshold must be positive")
    if now_monotonic < last_message_monotonic:
        raise ValueError("monotonic time cannot move backwards")
    return now_monotonic - last_message_monotonic >= threshold_seconds


def _time(value: object) -> datetime:
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("attestation timestamp must be aware")
    return parsed.astimezone(timezone.utc)


def evaluate_shard_soak(samples: Sequence[Mapping[str, Any]], *, configured_symbols: int, policy: ShardSoakPolicy) -> dict[str, Any]:
    ordered = sorted(samples, key=lambda item: _time(item["observed_at"]))
    reasons: list[str] = []
    historical_gap_count = 0
    historical_process_restart_count = 0
    suffix_start = 0
    for index, (previous, current) in enumerate(zip(ordered, ordered[1:]), start=1):
        gap = (_time(current["observed_at"]) - _time(previous["observed_at"])).total_seconds()
        if gap > policy.maximum_attestation_gap_seconds:
            historical_gap_count += 1
            suffix_start = index
        previous_run = previous.get("run_id")
        current_run = current.get("run_id")
        if current_run is not None and current_run != previous_run:
            historical_process_restart_count += 1
            suffix_start = index
    active = ordered[suffix_start:]
    if not active:
        reasons.append("NO_ATTESTATIONS")
        span = max_gap = 0.0
    else:
        times = [_time(item["observed_at"]) for item in active]
        span = (times[-1] - times[0]).total_seconds()
        max_gap = max(((b - a).total_seconds() for a, b in zip(times, times[1:])), default=0.0)
    coverage_samples = []
    if active:
        first_at = _time(active[0]["observed_at"])
        coverage_samples = [
            item for item in active
            if (_time(item["observed_at"]) - first_at).total_seconds()
            >= policy.symbol_stale_after_seconds
        ]
    coverage = min((float(item.get("symbol_coverage", 0)) for item in coverage_samples), default=0.0)
    unexpected = sum(int(item.get("unexpected_symbol_count", 0)) for item in active)
    errors = sum(int(item.get("connection_error_count", 0)) for item in active[-1:])
    silence_reconnects = max((int(item.get("silence_reconnect_count", 0)) for item in active), default=0)
    rss_rate = handle_rate = 0.0
    if len(active) >= 2 and span > 0:
        first, last = active[0], active[-1]
        rss_rate = max(0, int(last.get("rss_bytes", 0)) - int(first.get("rss_bytes", 0))) * 86400 / span
        handle_rate = max(0, int(last.get("handle_count", 0)) - int(first.get("handle_count", 0))) * 86400 / span
    gates = {
        "minimum_span": span >= policy.minimum_span_seconds,
        "attestation_continuity": max_gap <= policy.maximum_attestation_gap_seconds,
        "symbol_coverage": coverage >= policy.minimum_symbol_coverage,
        "reconnect_observed": max((int(item.get("reconnect_count", 0)) for item in active), default=0) >= 1,
        "no_unexpected_symbols": unexpected == 0,
        "resource_growth": rss_rate <= policy.maximum_rss_growth_bytes_per_day and handle_rate <= policy.maximum_handle_growth_per_day,
        "closed_h1_storage_observed": any(int(item.get("closed_h1_rows", 0)) > 0 for item in active),
        "rest_request_budget_preserved": bool(active) and all(int(item.get("rest_request_count", -1)) == 0 for item in active),
    }
    reasons.extend(f"{name.upper()}_INCOMPLETE" for name, passed in gates.items() if not passed)
    ready = bool(active) and all(gates.values())
    return {
        "schema_version": 1,
        "policy_version": "reliable-altcoin-shard-soak-v1",
        "status": "LOCAL_SOAK_READY_FOR_REVIEW" if ready else "COLLECTING" if not unexpected else "WARNING",
        "ready": ready,
        "configured_symbols": configured_symbols,
        "sample_count": len(active),
        "total_sample_count": len(ordered),
        "historical_attestation_gap_count": historical_gap_count,
        "historical_process_restart_count": historical_process_restart_count,
        "span_seconds": span,
        "maximum_attestation_gap_seconds": max_gap,
        "minimum_symbol_coverage": coverage,
        "connection_error_count": errors,
        "silence_reconnect_count": silence_reconnects,
        "rss_growth_bytes_per_day": rss_rate,
        "handle_growth_per_day": handle_rate,
        "gates": gates,
        "reason_codes": reasons,
        "authority": {"deploy_discovery_shadow": False, "change_strategy": False, "paper_orders": False, "real_order_submission": False},
    }
