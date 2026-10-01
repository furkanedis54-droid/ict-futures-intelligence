"""Pure start attestation and continuity rules for VPS staging windows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any


_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_ROLES = frozenset({"LOCAL_CANONICAL", "VPS_NON_CANONICAL"})
_COUNTERS = (
    "attempt_count", "http_418_count", "http_429_count",
    "terminal_failure_count",
)


def runtime_snapshot_from_heartbeats(
    shadow: Mapping[str, Any], derivatives: Mapping[str, Any]
) -> dict[str, Any]:
    """Extract only continuity facts; no host I/O or trading decision."""
    shadow_requests = _nested(shadow, "extended_soak_telemetry", "requests")
    derivative_requests = _nested(
        derivatives, "extended_soak_telemetry", "requests"
    )
    return {
        "heartbeat_generated_at": {
            "shadow": shadow.get("generated_at"),
            "derivatives": derivatives.get("generated_at"),
        },
        "statuses": {
            "shadow": _nested(shadow, "panel_health", "status"),
            "strategy": _nested(shadow, "strategy_pipeline_health", "status"),
            "derivatives": _nested(derivatives, "sidecar_health", "status"),
        },
        "processes": {
            "shadow_supervisor_pid": shadow.get("supervisor_pid"),
            "shadow_child_pid": shadow.get("collector_pid"),
            "derivatives_supervisor_pid": derivatives.get("supervisor_pid"),
            "derivatives_child_pid": derivatives.get("child_pid"),
        },
        "restart_counts": {
            "shadow": shadow.get("restart_count"),
            "derivatives": derivatives.get("restart_count"),
        },
        "request_counters": {
            "shadow": {field: shadow_requests.get(field) for field in _COUNTERS},
            "derivatives": {
                field: derivative_requests.get(field) for field in _COUNTERS
            },
        },
        "watermarks": {
            "htf_market": _nested(
                shadow, "panel_health", "latest_complete_event_time"
            ),
            "strategy": _nested(
                shadow, "strategy_pipeline_health", "latest_complete_event_time"
            ),
            "derivatives": _nested(
                derivatives, "sidecar_health", "target_event_at"
            ) or _nested(derivatives, "last_run", "target_event_at"),
        },
        "authority": {
            "observation_only": (
                shadow.get("authority") == "OBSERVATION_ONLY"
                and derivatives.get("authority") == "OBSERVATION_ONLY"
            ),
            "strategy_decisions_changed": derivatives.get("strategy_decisions"),
            "paper_orders": derivatives.get("paper_orders"),
            "real_orders": bool(
                shadow.get("real_order_submission")
                or derivatives.get("real_order_submission")
            ),
        },
    }


def create_start_attestation(
    *,
    role: str,
    host_id: str,
    revision: str,
    window_started_at: datetime,
    generated_at: datetime,
    runtime: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> dict[str, Any]:
    _validate_policy(policy)
    started = _utc(window_started_at)
    generated = _utc(generated_at)
    if role not in _ROLES:
        raise ValueError("unsupported staging role")
    if not isinstance(host_id, str) or not host_id.strip():
        raise ValueError("host_id must be non-empty")
    if not isinstance(revision, str) or _REVISION.fullmatch(revision) is None:
        raise ValueError("revision must be a full Git object id")
    if started.minute or started.second or started.microsecond:
        raise ValueError("window start must be aligned to an exact UTC hour")
    lead = (started - generated).total_seconds()
    if not 0 <= lead <= policy["maximum_start_lead_seconds"]:
        raise ValueError("attestation must be created shortly before window start")
    _validate_runtime(runtime)
    for timestamp in runtime["heartbeat_generated_at"].values():
        age = (generated - _parse_utc(timestamp)).total_seconds()
        if not 0 <= age <= policy["heartbeat_fresh_seconds"]:
            raise ValueError("runtime heartbeat is stale at window start")
    ended = started + timedelta(seconds=policy["window_seconds"])
    payload = {
        "schema_version": 1,
        "policy_version": "vps-staging-window-v1",
        "generated_at": generated.isoformat(),
        "role": role,
        "host_id": host_id.strip(),
        "code": {"revision": revision},
        "window": {"started_at": started.isoformat(), "ended_at": ended.isoformat()},
        "baseline": _canonical(runtime),
        "authority": {
            "observation_only": True,
            "canonical_role_changed": False,
            "service_stop_authorized": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }
    payload["attestation_sha256"] = _digest(payload)
    return payload


def make_ledger_entry(
    attestation: Mapping[str, Any], *, sequence: int, previous_entry_sha256: str | None
) -> dict[str, Any]:
    validate_start_attestation(attestation)
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence <= 0:
        raise ValueError("ledger sequence must be positive")
    if sequence == 1:
        if previous_entry_sha256 is not None:
            raise ValueError("first ledger entry cannot have a predecessor")
    elif not isinstance(previous_entry_sha256, str) or _SHA256.fullmatch(
        previous_entry_sha256
    ) is None:
        raise ValueError("ledger predecessor hash is invalid")
    entry = {
        "schema_version": 1,
        "event_type": "STAGING_WINDOW_STARTED",
        "sequence": sequence,
        "previous_entry_sha256": previous_entry_sha256,
        "attestation_sha256": attestation["attestation_sha256"],
        "role": attestation["role"],
        "host_id": attestation["host_id"],
        "window": attestation["window"],
        "revision": attestation["code"]["revision"],
        "authority": attestation["authority"],
    }
    entry["entry_sha256"] = _digest(entry)
    return entry


def validate_ledger(entries: Sequence[Mapping[str, Any]]) -> None:
    previous: str | None = None
    seen_windows: set[tuple[str, str]] = set()
    for sequence, source in enumerate(entries, start=1):
        entry = dict(source)
        claimed = entry.pop("entry_sha256", None)
        if entry.get("schema_version") != 1:
            raise ValueError("invalid ledger schema")
        if entry.get("event_type") != "STAGING_WINDOW_STARTED":
            raise ValueError("invalid ledger event type")
        if entry.get("sequence") != sequence:
            raise ValueError("non-contiguous ledger sequence")
        if entry.get("previous_entry_sha256") != previous:
            raise ValueError("broken ledger predecessor chain")
        if not isinstance(claimed, str) or claimed != _digest(entry):
            raise ValueError("ledger entry hash mismatch")
        key = (str(entry.get("role")), str(_nested(entry, "window", "started_at")))
        if key in seen_windows:
            raise ValueError("duplicate staging window in ledger")
        seen_windows.add(key)
        previous = claimed


def validate_start_attestation(attestation: Mapping[str, Any]) -> None:
    payload = dict(attestation)
    claimed = payload.pop("attestation_sha256", None)
    if payload.get("schema_version") != 1:
        raise ValueError("invalid attestation schema")
    if payload.get("policy_version") != "vps-staging-window-v1":
        raise ValueError("invalid attestation policy")
    if not isinstance(claimed, str) or claimed != _digest(payload):
        raise ValueError("attestation hash mismatch")
    if payload.get("role") not in _ROLES:
        raise ValueError("invalid attestation role")
    if not isinstance(payload.get("host_id"), str) or not payload["host_id"]:
        raise ValueError("invalid attestation host")
    if not isinstance(_nested(payload, "code", "revision"), str) or _REVISION.fullmatch(
        _nested(payload, "code", "revision")
    ) is None:
        raise ValueError("invalid attestation revision")
    generated = _parse_utc(payload.get("generated_at"))
    started = _parse_utc(_nested(payload, "window", "started_at"))
    ended = _parse_utc(_nested(payload, "window", "ended_at"))
    if (ended - started).total_seconds() != 172800:
        raise ValueError("invalid attestation window duration")
    lead = (started - generated).total_seconds()
    if not 0 <= lead <= 900:
        raise ValueError("invalid attestation generation time")
    _validate_runtime(payload.get("baseline", {}))
    authority = payload.get("authority", {})
    if not (
        authority.get("observation_only") is True
        and authority.get("canonical_role_changed") is False
        and authority.get("service_stop_authorized") is False
        and authority.get("strategy_decisions_changed") is False
        and authority.get("paper_orders") is False
        and authority.get("real_orders") is False
    ):
        raise ValueError("attestation authority is unsafe")


def evaluate_window_continuity(
    *,
    attestation: Mapping[str, Any],
    role: str,
    host_id: str,
    revision: str,
    window_started_at: datetime,
    window_ended_at: datetime,
    current_runtime: Mapping[str, Any],
    policy: Mapping[str, Any],
) -> dict[str, Any]:
    _validate_policy(policy)
    validate_start_attestation(attestation)
    _validate_runtime(current_runtime)
    identity_safe = (
        attestation.get("role") == role
        and attestation.get("host_id") == host_id
        and _nested(attestation, "code", "revision") == revision
        and _nested(attestation, "window", "started_at")
        == _utc(window_started_at).isoformat()
        and _nested(attestation, "window", "ended_at")
        == _utc(window_ended_at).isoformat()
    )
    baseline = attestation["baseline"]
    process_safe = baseline["processes"] == current_runtime["processes"]
    restart_safe = baseline["restart_counts"] == current_runtime["restart_counts"]
    deltas: dict[str, dict[str, int]] = {}
    counters_monotonic = True
    for family in ("shadow", "derivatives"):
        deltas[family] = {}
        for field in _COUNTERS:
            before = baseline["request_counters"][family][field]
            after = current_runtime["request_counters"][family][field]
            if after < before:
                counters_monotonic = False
            deltas[family][field] = after - before
    safe = bool(identity_safe and process_safe and restart_safe and counters_monotonic)
    return {
        "safe": safe,
        "identity_safe": identity_safe,
        "process_identity_continuous": process_safe,
        "restart_counts_continuous": restart_safe,
        "request_counters_monotonic": counters_monotonic,
        "request_counter_deltas": deltas,
        "attestation_sha256": attestation["attestation_sha256"],
    }


def _validate_runtime(runtime: Mapping[str, Any]) -> None:
    generated = runtime.get("heartbeat_generated_at", {})
    if set(generated) != {"shadow", "derivatives"}:
        raise ValueError("heartbeat timestamps are incomplete")
    for timestamp in generated.values():
        _parse_utc(timestamp)
    if any(runtime.get("statuses", {}).get(name) != "FRESH" for name in (
        "shadow", "strategy", "derivatives"
    )):
        raise ValueError("all runtime lanes must be FRESH")
    if any(
        not isinstance(value, int) or isinstance(value, bool) or value <= 0
        for value in runtime.get("processes", {}).values()
    ):
        raise ValueError("all process identities must be positive integers")
    if any(
        not isinstance(value, int) or isinstance(value, bool) or value < 0
        for value in runtime.get("restart_counts", {}).values()
    ):
        raise ValueError("restart counters must be non-negative integers")
    for family in ("shadow", "derivatives"):
        counters = runtime.get("request_counters", {}).get(family, {})
        if any(
            not isinstance(counters.get(field), int)
            or isinstance(counters.get(field), bool)
            or counters[field] < 0
            for field in _COUNTERS
        ):
            raise ValueError("request counters must be non-negative integers")
    authority = runtime.get("authority", {})
    if not (
        authority.get("observation_only") is True
        and authority.get("strategy_decisions_changed") is False
        and authority.get("paper_orders") is False
        and authority.get("real_orders") is False
    ):
        raise ValueError("runtime authority is unsafe")


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1 or policy.get("policy_version") != "vps-staging-window-v1":
        raise ValueError("unexpected staging-window policy")
    if policy.get("authority") != "READ_ONLY_STAGING_WINDOW_ATTESTATION":
        raise ValueError("staging-window authority must remain read only")
    for field in (
        "window_seconds", "maximum_start_lead_seconds", "heartbeat_fresh_seconds"
    ):
        if not isinstance(policy.get(field), int) or isinstance(policy[field], bool) or policy[field] <= 0:
            raise ValueError(f"{field} must be positive")
    if policy.get("observation_only") is not True:
        raise ValueError("observation_only must remain true")
    if policy.get("require_process_identity_continuity") is not True:
        raise ValueError("process identity continuity must remain required")
    if policy.get("require_restart_count_continuity") is not True:
        raise ValueError("restart-count continuity must remain required")
    for field in (
        "canonical_role_changed", "service_stop_authorized",
        "strategy_decisions_changed", "paper_orders", "real_orders",
    ):
        if policy.get(field) is not False:
            raise ValueError(f"{field} must remain false")


def _nested(value: Mapping[str, Any], *keys: str) -> Any:
    current: Any = value
    for key in keys:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    return current


def _canonical(value: Any) -> Any:
    return json.loads(json.dumps(value, sort_keys=True, separators=(",", ":")))


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("timestamp must use UTC")
    return value


def _parse_utc(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    return _utc(datetime.fromisoformat(value.replace("Z", "+00:00")))
