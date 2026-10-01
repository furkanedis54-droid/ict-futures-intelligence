"""Pure acceptance evaluation for a local/VPS parallel staging window."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta, timezone
from enum import StrEnum
import re
from typing import Any


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_GIT_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_ROLES = frozenset({"LOCAL_CANONICAL", "VPS_NON_CANONICAL"})


class StagingComparisonStatus(StrEnum):
    READY_FOR_CUTOVER_REVIEW = "READY_FOR_CUTOVER_REVIEW"
    AUTHORITY_UNSAFE = "AUTHORITY_UNSAFE"
    EVIDENCE_INVALID = "EVIDENCE_INVALID"
    WINDOW_INCOMPLETE = "WINDOW_INCOMPLETE"
    HEALTH_BLOCKED = "HEALTH_BLOCKED"
    SEMANTIC_MISMATCH = "SEMANTIC_MISMATCH"


def evaluate_staging_comparison(
    *,
    local: Mapping[str, Any],
    vps: Mapping[str, Any],
    authority_flags: Mapping[str, Any],
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Compare prebuilt evidence only; never stop or promote either host."""
    now = _utc(generated_at)
    _validate_policy(policy)

    authority_fields = (
        "cutover_authorized",
        "canonical_role_changed",
        "service_stop_authorized",
        "data_migration_authorized",
        "strategy_decisions_changed",
        "paper_orders",
        "real_orders",
    )
    authority_checks = {
        field: policy.get(field) is False and authority_flags.get(field) is False
        for field in authority_fields
    }
    authority_safe = all(authority_checks.values())

    local_shape = _shape_checks(local, "LOCAL_CANONICAL")
    vps_shape = _shape_checks(vps, "VPS_NON_CANONICAL")
    distinct_hosts = (
        isinstance(local.get("host_id"), str)
        and isinstance(vps.get("host_id"), str)
        and local.get("host_id") != vps.get("host_id")
    )
    same_revision = _nested(local, "code", "revision") == _nested(
        vps, "code", "revision"
    ) and _git_revision(_nested(local, "code", "revision"))
    same_window = (
        _nested(local, "window", "started_at")
        == _nested(vps, "window", "started_at")
        and _nested(local, "window", "ended_at")
        == _nested(vps, "window", "ended_at")
    )
    evidence_checks = {
        "local_shape": all(local_shape.values()),
        "vps_shape": all(vps_shape.values()),
        "distinct_hosts": distinct_hosts,
        "same_revision": same_revision,
        "same_window": same_window,
    }
    evidence_safe = all(evidence_checks.values())

    local_window = _window_checks(local, policy, now)
    vps_window = _window_checks(vps, policy, now)
    local_coverage = _coverage_checks(local, policy)
    vps_coverage = _coverage_checks(vps, policy)
    window_checks = {
        "local_window": all(local_window.values()),
        "vps_window": all(vps_window.values()),
        "local_coverage": all(local_coverage.values()),
        "vps_coverage": all(vps_coverage.values()),
    }
    window_safe = all(window_checks.values())

    local_health = _health_checks(local, policy)
    vps_health = _health_checks(vps, policy)
    local_authority = _evidence_authority_checks(local)
    vps_authority = _evidence_authority_checks(vps)
    health_checks = {
        "local_health": all(local_health.values()),
        "vps_health": all(vps_health.values()),
        "local_authority": all(local_authority.values()),
        "vps_authority": all(vps_authority.values()),
    }
    health_safe = all(health_checks.values())

    digest_families = ("htf_market", "strategy", "derivatives")
    expected_digest_counts = {
        "htf_market": policy["required_htf_live_panels"],
        "strategy": policy["required_htf_live_panels"],
        "derivatives": policy["required_derivative_live_panels"],
    }
    expected_digest_steps = {
        "htf_market": 3600,
        "strategy": 3600,
        "derivatives": 300,
    }
    digest_rows: dict[str, Any] = {}
    total_mismatches = 0
    digest_shapes_valid = True
    for family in digest_families:
        local_digests = _nested(local, "digests", family)
        vps_digests = _nested(vps, "digests", family)
        valid = _digest_map(local_digests) and _digest_map(vps_digests)
        digest_shapes_valid = digest_shapes_valid and valid
        local_map = local_digests if isinstance(local_digests, Mapping) else {}
        vps_map = vps_digests if isinstance(vps_digests, Mapping) else {}
        keys = sorted(set(local_map) | set(vps_map))
        mismatches = [key for key in keys if local_map.get(key) != vps_map.get(key)]
        expected_keys = _expected_digest_keys(
            local,
            count=expected_digest_counts[family],
            step_seconds=expected_digest_steps[family],
        )
        total_mismatches += len(mismatches)
        digest_rows[family] = {
            "local_count": len(local_map),
            "vps_count": len(vps_map),
            "mismatch_count": len(mismatches),
            "mismatch_keys": mismatches,
            "local_expected_keys": set(local_map) == expected_keys,
            "vps_expected_keys": set(vps_map) == expected_keys,
        }
    exact_digest_counts = all(
        digest_rows[family]["local_count"] == expected
        and digest_rows[family]["vps_count"] == expected
        for family, expected in expected_digest_counts.items()
    )
    semantic_checks = {
        "digest_shapes_valid": digest_shapes_valid,
        "exact_digest_counts": exact_digest_counts,
        "exact_digest_timestamps": all(
            row["local_expected_keys"] and row["vps_expected_keys"]
            for row in digest_rows.values()
        ),
        "mismatches_within_limit": total_mismatches
        <= policy["maximum_digest_mismatches"],
    }
    semantic_safe = all(semantic_checks.values())

    if not authority_safe:
        status = StagingComparisonStatus.AUTHORITY_UNSAFE
    elif not evidence_safe:
        status = StagingComparisonStatus.EVIDENCE_INVALID
    elif not window_safe:
        status = StagingComparisonStatus.WINDOW_INCOMPLETE
    elif not health_safe:
        status = StagingComparisonStatus.HEALTH_BLOCKED
    elif not semantic_safe:
        status = StagingComparisonStatus.SEMANTIC_MISMATCH
    else:
        status = StagingComparisonStatus.READY_FOR_CUTOVER_REVIEW

    return {
        "schema_version": 1,
        "policy_version": "vps-staging-comparison-v1",
        "generated_at": now.isoformat(),
        "status": status.value,
        "evidence": {
            "safe": evidence_safe,
            "checks": evidence_checks,
            "local_shape": local_shape,
            "vps_shape": vps_shape,
        },
        "window": {
            "safe": window_safe,
            "checks": window_checks,
            "local": {"window": local_window, "coverage": local_coverage},
            "vps": {"window": vps_window, "coverage": vps_coverage},
        },
        "health": {
            "safe": health_safe,
            "checks": health_checks,
            "local": {"health": local_health, "authority": local_authority},
            "vps": {"health": vps_health, "authority": vps_authority},
        },
        "semantics": {
            "safe": semantic_safe,
            "checks": semantic_checks,
            "total_mismatch_count": total_mismatches,
            "families": digest_rows,
        },
        "authority": {
            "safe": authority_safe,
            "checks": authority_checks,
            **{field: False for field in authority_fields},
        },
    }


def _shape_checks(evidence: Mapping[str, Any], role: str) -> dict[str, bool]:
    window_attestation = evidence.get("window_attestation")
    attestation_safe = bool(
        isinstance(window_attestation, Mapping)
        and _sha(window_attestation.get("attestation_sha256"))
        and window_attestation.get("process_identity_continuous") is True
        and window_attestation.get("restart_counts_continuous") is True
        and window_attestation.get("request_counters_monotonic") is True
    )
    return {
        "schema": evidence.get("schema_version") == 1,
        "policy": evidence.get("policy_version") == "vps-staging-evidence-v1",
        "role": evidence.get("role") == role and role in _ROLES,
        "host_id": isinstance(evidence.get("host_id"), str)
        and bool(evidence.get("host_id")),
        "generated_at": _try_utc(evidence.get("generated_at")),
        "window_attestation": attestation_safe,
    }


def _window_checks(
    evidence: Mapping[str, Any], policy: Mapping[str, Any], now: datetime
) -> dict[str, bool]:
    started = _try_parse(_nested(evidence, "window", "started_at"))
    ended = _try_parse(_nested(evidence, "window", "ended_at"))
    generated = _try_parse(evidence.get("generated_at"))
    ordered = started is not None and ended is not None and started < ended
    duration = (ended - started).total_seconds() if ordered else -1
    return {
        "ordered": ordered,
        "minimum_duration": duration >= policy["minimum_window_seconds"],
        "closed_before_generation": bool(
            ended is not None and generated is not None and ended <= generated <= now
        ),
    }


def _coverage_checks(
    evidence: Mapping[str, Any], policy: Mapping[str, Any]
) -> dict[str, bool]:
    coverage = evidence.get("coverage")
    if not isinstance(coverage, Mapping):
        return {"shape": False}
    return {
        "shape": True,
        "htf_symbol_count": coverage.get("htf_symbol_count")
        == policy["expected_htf_symbol_count"],
        "derivative_eligible_count": coverage.get("derivative_eligible_count")
        == policy["expected_derivative_eligible_count"],
        "htf_live_panels": coverage.get("htf_live_panel_count")
        == policy["required_htf_live_panels"],
        "derivative_live_panels": coverage.get("derivative_live_panel_count")
        == policy["required_derivative_live_panels"],
        "no_recovered_htf": coverage.get("htf_recovered_panel_count") == 0,
        "no_recovered_derivatives": coverage.get(
            "derivative_recovered_panel_count"
        )
        == 0,
    }


def _health_checks(
    evidence: Mapping[str, Any], policy: Mapping[str, Any]
) -> dict[str, bool]:
    health = evidence.get("health")
    if not isinstance(health, Mapping):
        return {"shape": False}
    offset = health.get("absolute_clock_offset_seconds")
    return {
        "shape": True,
        "shadow_fresh": health.get("shadow_status") == "FRESH",
        "strategy_fresh": health.get("strategy_status") == "FRESH",
        "derivatives_fresh": health.get("derivatives_status") == "FRESH",
        "database_ok": health.get("database_quick_check") == "ok",
        "backup_verified": health.get("backup_status") == "VERIFIED",
        "no_unresolved_gaps": health.get("unresolved_gap_count")
        == policy["maximum_unresolved_gaps"],
        "http_418": _nonnegative_within(
            health.get("http_418_count"), policy["maximum_http_418_count"]
        ),
        "http_429": _nonnegative_within(
            health.get("http_429_count"), policy["maximum_http_429_count"]
        ),
        "terminal_failures": _nonnegative_within(
            health.get("terminal_failure_count"),
            policy["maximum_terminal_failure_count"],
        ),
        "clock": isinstance(offset, (int, float))
        and not isinstance(offset, bool)
        and 0 <= offset <= policy["maximum_absolute_clock_offset_seconds"],
    }


def _evidence_authority_checks(evidence: Mapping[str, Any]) -> dict[str, bool]:
    authority = evidence.get("authority")
    if not isinstance(authority, Mapping):
        return {"shape": False}
    return {
        "shape": True,
        "observation_only": authority.get("observation_only") is True,
        "canonical_write": authority.get("canonical_write")
        is (evidence.get("role") == "LOCAL_CANONICAL"),
        "paper_orders": authority.get("paper_orders") is False,
        "real_orders": authority.get("real_orders") is False,
        "strategy_changes": authority.get("strategy_decisions_changed") is False,
    }


def _digest_map(value: Any) -> bool:
    return isinstance(value, Mapping) and all(
        isinstance(key, str)
        and _try_utc(key)
        and isinstance(digest, str)
        and _SHA256.fullmatch(digest) is not None
        for key, digest in value.items()
    )


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1:
        raise ValueError("unexpected comparison schema_version")
    if policy.get("policy_version") != "vps-staging-comparison-v1":
        raise ValueError("unexpected comparison policy_version")
    if policy.get("authority") != "READ_ONLY_STAGING_COMPARISON":
        raise ValueError("comparison must remain read only")
    for field in (
        "minimum_window_seconds",
        "expected_htf_symbol_count",
        "expected_derivative_eligible_count",
        "required_htf_live_panels",
        "required_derivative_live_panels",
    ):
        value = policy.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"{field} must be a positive integer")
    for field in (
        "maximum_digest_mismatches",
        "maximum_unresolved_gaps",
        "maximum_http_418_count",
        "maximum_http_429_count",
        "maximum_terminal_failure_count",
    ):
        value = policy.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{field} must be a non-negative integer")
    for field in (
        "cutover_authorized",
        "canonical_role_changed",
        "service_stop_authorized",
        "data_migration_authorized",
        "strategy_decisions_changed",
        "paper_orders",
        "real_orders",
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


def _sha(value: Any) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _git_revision(value: Any) -> bool:
    return isinstance(value, str) and _GIT_REVISION.fullmatch(value) is not None


def _nonnegative_within(value: Any, maximum: int) -> bool:
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= maximum
    )


def _expected_digest_keys(
    evidence: Mapping[str, Any], *, count: int, step_seconds: int
) -> set[str]:
    started = _try_parse(_nested(evidence, "window", "started_at"))
    if started is None:
        return set()
    return {
        (started + timedelta(seconds=step_seconds * index)).isoformat()
        for index in range(1, count + 1)
    }


def _try_parse(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return _utc(parsed)
    except (TypeError, ValueError):
        return None


def _try_utc(value: Any) -> bool:
    return _try_parse(value) is not None


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("timestamp must use UTC")
    return value
