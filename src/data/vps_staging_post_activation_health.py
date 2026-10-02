"""Pure acceptance rules for read-only VPS post-activation observations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from enum import StrEnum
import re
from typing import Any


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REVISION = re.compile(r"^[0-9a-f]{40}$")


class PostActivationStatus(StrEnum):
    READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW = (
        "READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW"
    )
    AUTHORITY_UNSAFE = "AUTHORITY_UNSAFE"
    PLATFORM_BLOCKED = "PLATFORM_BLOCKED"
    PREREQUISITE_BLOCKED = "PREREQUISITE_BLOCKED"
    SOFTWARE_DRIFT = "SOFTWARE_DRIFT"
    SERVICE_HEALTH_BLOCKED = "SERVICE_HEALTH_BLOCKED"
    RUNTIME_HEALTH_BLOCKED = "RUNTIME_HEALTH_BLOCKED"
    DATABASE_HEALTH_BLOCKED = "DATABASE_HEALTH_BLOCKED"


def evaluate_post_activation_health(
    *,
    post_install: Mapping[str, Any],
    post_install_sha256: str | None,
    activation_review: Mapping[str, Any],
    activation_review_sha256: str | None,
    current_revision: str,
    platform_evidence: Mapping[str, Any],
    service_states: Sequence[Mapping[str, Any]],
    shadow_heartbeat: Mapping[str, Any],
    derivatives_heartbeat: Mapping[str, Any],
    database_checks: Mapping[str, Any],
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Evaluate observed staging health without granting start/cutover authority."""
    now = _utc(generated_at)
    _validate_policy(policy)
    authority_fields = (
        "commands_executed", "staging_window_authorized",
        "canonical_role_change_authorized", "local_service_stop_authorized",
        "data_migration_authorized", "strategy_decisions_changed",
        "paper_orders", "real_orders",
    )
    authority_safe = all(policy.get(field) is False for field in authority_fields)
    platform_safe = bool(
        platform_evidence.get("system") == "Linux"
        and platform_evidence.get("systemctl_available") is True
    )

    post_age = _age(now, post_install.get("generated_at"))
    review_age = _age(now, activation_review.get("generated_at"))
    post_authority = post_install.get("authority", {})
    review_authority = activation_review.get("authority", {})
    post_safe = bool(
        post_install.get("schema_version") == 1
        and post_install.get("policy_version") == "vps-staging-installation-attestation-v1"
        and post_install.get("status") == policy["required_post_install_status"]
        and post_install.get("installation_completed") is True
        and _valid_hash(post_install_sha256)
        and _fresh(post_age, policy["maximum_input_age_seconds"], policy)
        and isinstance(post_authority, Mapping)
        and post_authority.get("safe") is True
        and all(post_authority.get(field) is False for field in (
            "service_activation_authorized", "canonical_role_change_authorized",
            "local_service_stop_authorized", "data_migration_authorized",
            "strategy_decisions_changed", "paper_orders", "real_orders",
        ))
    )
    review_safe = bool(
        activation_review.get("schema_version") == 1
        and activation_review.get("policy_version") == "vps-staging-service-activation-review-v1"
        and activation_review.get("status") == policy["required_activation_review_status"]
        and _valid_hash(activation_review_sha256)
        and _fresh(review_age, policy["maximum_input_age_seconds"], policy)
        and _nested(activation_review, "installation_attestation", "sha256")
        == post_install_sha256
        and isinstance(review_authority, Mapping)
        and review_authority.get("safe") is True
        and all(review_authority.get(field) is False for field in (
            "commands_executed", "service_activation_authorized",
            "canonical_role_change_authorized", "local_service_stop_authorized",
            "data_migration_authorized", "strategy_decisions_changed",
            "paper_orders", "real_orders",
        ))
    )
    prerequisites_safe = post_safe and review_safe

    revisions = (
        post_install.get("software_revision"),
        _nested(activation_review, "software", "current_revision"),
        current_revision,
    )
    software_safe = bool(
        isinstance(current_revision, str)
        and _REVISION.fullmatch(current_revision) is not None
        and len(set(revisions)) == 1
    )

    states = {
        item.get("unit"): item
        for item in service_states
        if isinstance(item, Mapping) and isinstance(item.get("unit"), str)
    }
    expected_services = set(policy["services"])
    services_safe = bool(
        set(states) == expected_services
        and all(
            states[unit].get("active") is True
            and states[unit].get("enabled") is True
            for unit in expected_services
        )
    )

    shadow_age = _age(now, shadow_heartbeat.get("generated_at"))
    derivative_age = _age(now, derivatives_heartbeat.get("generated_at"))
    runtime_safe = bool(
        _fresh(shadow_age, policy["heartbeat_maximum_age_seconds"], policy)
        and _fresh(derivative_age, policy["heartbeat_maximum_age_seconds"], policy)
        and _nested(shadow_heartbeat, "panel_health", "status") == "FRESH"
        and _nested(shadow_heartbeat, "strategy_pipeline_health", "status") == "FRESH"
        and shadow_heartbeat.get("real_order_submission") is False
        and shadow_heartbeat.get("telegram_mutation") is False
        and _nested(derivatives_heartbeat, "sidecar_health", "status") == "FRESH"
        and derivatives_heartbeat.get("real_order_submission") is False
        and derivatives_heartbeat.get("telegram_mutation") is False
    )
    databases_safe = bool(
        database_checks.get("shadow") == "ok"
        and database_checks.get("derivatives") == "ok"
    )

    if not authority_safe:
        status = PostActivationStatus.AUTHORITY_UNSAFE
    elif not platform_safe:
        status = PostActivationStatus.PLATFORM_BLOCKED
    elif not prerequisites_safe:
        status = PostActivationStatus.PREREQUISITE_BLOCKED
    elif not software_safe:
        status = PostActivationStatus.SOFTWARE_DRIFT
    elif not services_safe:
        status = PostActivationStatus.SERVICE_HEALTH_BLOCKED
    elif not runtime_safe:
        status = PostActivationStatus.RUNTIME_HEALTH_BLOCKED
    elif not databases_safe:
        status = PostActivationStatus.DATABASE_HEALTH_BLOCKED
    else:
        status = PostActivationStatus.READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-post-activation-health-v1",
        "generated_at": now.isoformat(),
        "status": status.value,
        "platform": {"safe": platform_safe, **dict(platform_evidence)},
        "prerequisites": {
            "safe": prerequisites_safe,
            "post_install_safe": post_safe,
            "post_install_sha256": post_install_sha256,
            "post_install_age_seconds": post_age,
            "activation_review_safe": review_safe,
            "activation_review_sha256": activation_review_sha256,
            "activation_review_age_seconds": review_age,
        },
        "software": {
            "safe": software_safe,
            "post_install_revision": revisions[0],
            "activation_review_revision": revisions[1],
            "current_revision": current_revision,
        },
        "services": {"safe": services_safe, "states": list(states.values())},
        "runtime": {
            "safe": runtime_safe,
            "shadow_heartbeat_age_seconds": shadow_age,
            "derivatives_heartbeat_age_seconds": derivative_age,
            "shadow_status": _nested(shadow_heartbeat, "panel_health", "status"),
            "strategy_status": _nested(shadow_heartbeat, "strategy_pipeline_health", "status"),
            "derivatives_status": _nested(derivatives_heartbeat, "sidecar_health", "status"),
        },
        "databases": {"safe": databases_safe, **dict(database_checks)},
        "observations_only": {
            "systemctl_is_active": True,
            "systemctl_is_enabled": True,
            "heartbeat_reads": True,
            "sqlite_read_only_quick_check": True,
            "mutating_commands_invoked": False,
        },
        "authority": {
            "safe": authority_safe,
            **{field: False for field in authority_fields},
        },
    }


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1 or policy.get("policy_version") != "vps-staging-post-activation-health-v1":
        raise ValueError("unexpected post-activation policy")
    if policy.get("authority") != "READ_ONLY_POST_ACTIVATION_HEALTH":
        raise ValueError("post-activation health must remain read only")
    services = policy.get("services")
    if services != [
        "ict-derivatives-sidecar.service",
        "ict-forward-shadow.service",
        "ict-derivative-observability.timer",
    ]:
        raise ValueError("services must preserve the frozen activation order")
    for field in (
        "maximum_input_age_seconds", "maximum_future_skew_seconds",
        "heartbeat_maximum_age_seconds",
    ):
        value = policy.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{field} must be non-negative")
    for field in (
        "commands_executed", "staging_window_authorized",
        "canonical_role_change_authorized", "local_service_stop_authorized",
        "data_migration_authorized", "strategy_decisions_changed",
        "paper_orders", "real_orders",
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


def _valid_hash(value: Any) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _fresh(age: float | None, limit: int, policy: Mapping[str, Any]) -> bool:
    return bool(
        age is not None
        and -policy["maximum_future_skew_seconds"] <= age <= limit
    )


def _age(now: datetime, value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        return (now - _utc(datetime.fromisoformat(value.replace("Z", "+00:00")))).total_seconds()
    except (TypeError, ValueError):
        return None


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("timestamp must use UTC")
    return value
