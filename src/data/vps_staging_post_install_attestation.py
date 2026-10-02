"""Pure validation for read-only VPS post-install observations."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from enum import StrEnum
import re
from typing import Any


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REVISION = re.compile(r"^[0-9a-f]{40}$")
_UNIT = re.compile(r"^[a-z0-9][a-z0-9_.@-]+\.(?:service|timer)$")


class PostInstallStatus(StrEnum):
    INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW = (
        "INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW"
    )
    AUTHORITY_UNSAFE = "AUTHORITY_UNSAFE"
    PLATFORM_BLOCKED = "PLATFORM_BLOCKED"
    CHECKLIST_BLOCKED = "CHECKLIST_BLOCKED"
    SOFTWARE_DRIFT = "SOFTWARE_DRIFT"
    UNIT_INSTALLATION_INVALID = "UNIT_INSTALLATION_INVALID"
    SYSTEMD_VERIFICATION_FAILED = "SYSTEMD_VERIFICATION_FAILED"
    SERVICE_STATE_UNSAFE = "SERVICE_STATE_UNSAFE"


def evaluate_post_install_attestation(
    *,
    execution_checklist: Mapping[str, Any],
    execution_checklist_sha256: str | None,
    current_revision: str,
    platform_evidence: Mapping[str, Any],
    installed_units: Sequence[Mapping[str, Any]],
    systemd_evidence: Mapping[str, Any],
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Attest observed state only; never install, reload, start, or enable."""
    now = _utc(generated_at)
    _validate_policy(policy)
    authority_fields = (
        "commands_executed", "installation_authorized",
        "service_activation_authorized", "canonical_role_change_authorized",
        "local_service_stop_authorized", "data_migration_authorized",
        "strategy_decisions_changed", "paper_orders", "real_orders",
    )
    authority_safe = all(policy.get(field) is False for field in authority_fields)

    platform_safe = bool(
        platform_evidence.get("system") == "Linux"
        and platform_evidence.get("systemd_available") is True
        and platform_evidence.get("systemctl_available") is True
    )
    checklist_age = _age(now, execution_checklist.get("generated_at"))
    checklist_authority = execution_checklist.get("authority", {})
    checklist_safe = bool(
        execution_checklist.get("schema_version") == 1
        and execution_checklist.get("policy_version")
        == "vps-staging-execution-checklist-v1"
        and execution_checklist.get("status") == policy["required_checklist_status"]
        and _fresh(checklist_age, policy)
        and _valid_hash(execution_checklist_sha256)
        and isinstance(checklist_authority, Mapping)
        and checklist_authority.get("safe") is True
        and all(checklist_authority.get(field) is False for field in (
            "commands_executed", "service_enable_authorized",
            "service_start_authorized", "data_migration_authorized",
            "strategy_decisions_changed", "paper_orders", "real_orders",
        ))
    )

    checklist_revision = _nested(execution_checklist, "software", "current_revision")
    software_safe = bool(
        isinstance(current_revision, str)
        and _REVISION.fullmatch(current_revision) is not None
        and current_revision == checklist_revision
    )
    planned_files = _nested(execution_checklist, "sources", "files")
    planned_by_target = {
        item.get("target"): item
        for item in planned_files
        if isinstance(item, Mapping) and isinstance(item.get("target"), str)
    } if isinstance(planned_files, list) else {}
    observed_by_target = {
        item.get("target"): item
        for item in installed_units
        if isinstance(item, Mapping) and isinstance(item.get("target"), str)
    }
    unit_rows: list[dict[str, Any]] = []
    for expected in policy["units"]:
        target = expected["target"]
        planned = planned_by_target.get(target, {})
        observed = observed_by_target.get(target, {})
        planned_hash = planned.get("planned_sha256")
        observed_hash = observed.get("sha256")
        unit_rows.append({
            "unit": expected["unit"],
            "target": target,
            "exists": observed.get("exists") is True,
            "sha256": observed_hash,
            "planned_sha256": planned_hash,
            "matches": bool(
                observed.get("exists") is True
                and _valid_hash(planned_hash)
                and planned_hash == observed_hash
            ),
        })
    units_safe = bool(
        len(planned_by_target) == len(policy["units"])
        and len(observed_by_target) == len(policy["units"])
        and all(row["matches"] for row in unit_rows)
    )

    verify_passed = systemd_evidence.get("verify_return_code") == 0
    manager_reload_required = systemd_evidence.get("manager_reload_required")
    service_states = systemd_evidence.get("services")
    state_by_unit = {
        item.get("unit"): item
        for item in service_states
        if isinstance(item, Mapping) and isinstance(item.get("unit"), str)
    } if isinstance(service_states, list) else {}
    activatable = {item["unit"] for item in policy["units"] if item["activatable"]}
    service_state_safe = bool(
        set(state_by_unit) == activatable
        and all(
            state_by_unit[unit].get("active") is False
            and state_by_unit[unit].get("enabled") is False
            for unit in activatable
        )
    )
    systemd_safe = verify_passed and manager_reload_required is False

    if not authority_safe:
        status = PostInstallStatus.AUTHORITY_UNSAFE
    elif not platform_safe:
        status = PostInstallStatus.PLATFORM_BLOCKED
    elif not checklist_safe:
        status = PostInstallStatus.CHECKLIST_BLOCKED
    elif not software_safe:
        status = PostInstallStatus.SOFTWARE_DRIFT
    elif not units_safe:
        status = PostInstallStatus.UNIT_INSTALLATION_INVALID
    elif not systemd_safe:
        status = PostInstallStatus.SYSTEMD_VERIFICATION_FAILED
    elif not service_state_safe:
        status = PostInstallStatus.SERVICE_STATE_UNSAFE
    else:
        status = PostInstallStatus.INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW
    installation_complete = status == PostInstallStatus.INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-installation-attestation-v1",
        "generated_at": now.isoformat(),
        "status": status.value,
        "installation_completed": installation_complete,
        "execution_checklist_sha256": execution_checklist_sha256,
        "software_revision": current_revision,
        "platform": {"safe": platform_safe, **dict(platform_evidence)},
        "execution_checklist": {
            "safe": checklist_safe,
            "age_seconds": checklist_age,
            "status": execution_checklist.get("status"),
        },
        "software": {
            "safe": software_safe,
            "checklist_revision": checklist_revision,
            "current_revision": current_revision,
        },
        "installed_units": unit_rows,
        "unit_installation_safe": units_safe,
        "systemd": {
            "safe": systemd_safe,
            "verify_passed": verify_passed,
            "verify_return_code": systemd_evidence.get("verify_return_code"),
            "manager_reload_required": manager_reload_required,
            "service_state_safe": service_state_safe,
            "services": list(state_by_unit.values()),
        },
        "observations_only": {
            "systemd_analyze_verify": True,
            "systemctl_is_active": True,
            "systemctl_is_enabled": True,
            "systemctl_show_need_daemon_reload": True,
            "mutating_commands_invoked": False,
        },
        "authority": {
            "safe": authority_safe,
            **{field: False for field in authority_fields},
        },
    }


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1 or policy.get("policy_version") != "vps-staging-post-install-attestation-v1":
        raise ValueError("unexpected post-install policy")
    if policy.get("authority") != "READ_ONLY_POST_INSTALL_ATTESTATION":
        raise ValueError("post-install attestation must remain read only")
    units = policy.get("units")
    if not isinstance(units, list) or len(units) != 4:
        raise ValueError("exactly four units are required")
    names: list[str] = []
    targets: list[str] = []
    for item in units:
        if not isinstance(item, Mapping):
            raise ValueError("unit entry must be an object")
        unit = item.get("unit")
        target = item.get("target")
        if not isinstance(unit, str) or _UNIT.fullmatch(unit) is None:
            raise ValueError("invalid unit")
        if target != f"/etc/systemd/system/{unit}":
            raise ValueError("unit target must be exact")
        if not isinstance(item.get("activatable"), bool):
            raise ValueError("activatable must be boolean")
        names.append(unit)
        targets.append(target)
    if len(set(names)) != 4 or len(set(targets)) != 4:
        raise ValueError("units and targets must be unique")
    for field in ("maximum_checklist_age_seconds", "maximum_future_skew_seconds"):
        value = policy.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{field} must be non-negative")
    for field in (
        "commands_executed", "installation_authorized",
        "service_activation_authorized", "canonical_role_change_authorized",
        "local_service_stop_authorized", "data_migration_authorized",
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


def _valid_hash(value: Any) -> bool:
    return isinstance(value, str) and _SHA256.fullmatch(value) is not None


def _fresh(age: float | None, policy: Mapping[str, Any]) -> bool:
    return bool(
        age is not None
        and -policy["maximum_future_skew_seconds"]
        <= age
        <= policy["maximum_checklist_age_seconds"]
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
