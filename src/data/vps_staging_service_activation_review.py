"""Pure prepared-only VPS staging activation and rollback review."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from enum import StrEnum
import re
from typing import Any


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_UNIT = re.compile(r"^[a-z0-9][a-z0-9_.@-]+\.(?:service|timer)$")


class ActivationReviewStatus(StrEnum):
    READY_FOR_EXPLICIT_ACTIVATION_REVIEW = "READY_FOR_EXPLICIT_ACTIVATION_REVIEW"
    AUTHORITY_UNSAFE = "AUTHORITY_UNSAFE"
    CHECKLIST_BLOCKED = "CHECKLIST_BLOCKED"
    INSTALLATION_ATTESTATION_MISSING_OR_INVALID = (
        "INSTALLATION_ATTESTATION_MISSING_OR_INVALID"
    )
    SOFTWARE_DRIFT = "SOFTWARE_DRIFT"
    UNIT_DRIFT = "UNIT_DRIFT"
    SERVICE_STATE_UNSAFE = "SERVICE_STATE_UNSAFE"


def build_service_activation_review(
    *,
    execution_checklist: Mapping[str, Any],
    execution_checklist_sha256: str | None,
    installation_attestation: Mapping[str, Any],
    installation_attestation_sha256: str | None,
    current_revision: str,
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Prepare argv sequences only; never invoke or authorize systemd."""
    now = _utc(generated_at)
    _validate_policy(policy)
    authority_fields = (
        "commands_executed",
        "service_activation_authorized",
        "canonical_role_change_authorized",
        "local_service_stop_authorized",
        "data_migration_authorized",
        "strategy_decisions_changed",
        "paper_orders",
        "real_orders",
    )
    authority_safe = all(policy.get(field) is False for field in authority_fields)

    checklist_age = _age_seconds(now, execution_checklist.get("generated_at"))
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
            "commands_executed",
            "service_enable_authorized",
            "service_start_authorized",
            "data_migration_authorized",
            "strategy_decisions_changed",
            "paper_orders",
            "real_orders",
        ))
    )

    attestation_age = _age_seconds(now, installation_attestation.get("generated_at"))
    attestation_authority = installation_attestation.get("authority", {})
    attestation_safe = bool(
        installation_attestation.get("schema_version") == 1
        and installation_attestation.get("policy_version")
        == "vps-staging-installation-attestation-v1"
        and installation_attestation.get("status")
        == policy["required_attestation_status"]
        and installation_attestation.get("installation_completed") is True
        and installation_attestation.get("execution_checklist_sha256")
        == execution_checklist_sha256
        and _fresh(attestation_age, policy)
        and _valid_hash(installation_attestation_sha256)
        and isinstance(attestation_authority, Mapping)
        and attestation_authority.get("safe") is True
        and all(attestation_authority.get(field) is False for field in (
            "service_activation_authorized",
            "canonical_role_change_authorized",
            "local_service_stop_authorized",
            "data_migration_authorized",
            "strategy_decisions_changed",
            "paper_orders",
            "real_orders",
        ))
    )

    checklist_revision = _nested(execution_checklist, "software", "current_revision")
    attestation_revision = installation_attestation.get("software_revision")
    software_safe = bool(
        isinstance(current_revision, str)
        and _REVISION.fullmatch(current_revision) is not None
        and checklist_revision == current_revision == attestation_revision
    )

    expected_units = policy["installed_units"]
    checklist_files = _nested(execution_checklist, "sources", "files")
    checklist_by_target = {
        item.get("target"): item
        for item in checklist_files
        if isinstance(item, Mapping) and isinstance(item.get("target"), str)
    } if isinstance(checklist_files, list) else {}
    attested_files = installation_attestation.get("installed_units")
    attested_by_target = {
        item.get("target"): item
        for item in attested_files
        if isinstance(item, Mapping) and isinstance(item.get("target"), str)
    } if isinstance(attested_files, list) else {}
    unit_rows: list[dict[str, Any]] = []
    for expected in expected_units:
        target = expected["target"]
        checklist_file = checklist_by_target.get(target, {})
        attested_file = attested_by_target.get(target, {})
        planned_hash = checklist_file.get("planned_sha256")
        installed_hash = attested_file.get("sha256")
        unit_rows.append({
            "unit": expected["unit"],
            "target": target,
            "planned_sha256": planned_hash,
            "installed_sha256": installed_hash,
            "matches": bool(
                _valid_hash(planned_hash)
                and planned_hash == installed_hash
                and attested_file.get("exists") is True
            ),
        })
    unit_safe = bool(
        len(checklist_by_target) == len(expected_units)
        and len(attested_by_target) == len(expected_units)
        and all(row["matches"] for row in unit_rows)
        and _nested(installation_attestation, "systemd", "verify_passed") is True
        and _nested(installation_attestation, "systemd", "manager_reload_required")
        is False
    )

    activatable = set(policy["activation_order"])
    service_states = _nested(installation_attestation, "systemd", "services")
    state_by_unit = {
        item.get("unit"): item
        for item in service_states
        if isinstance(item, Mapping) and isinstance(item.get("unit"), str)
    } if isinstance(service_states, list) else {}
    service_state_safe = bool(
        set(state_by_unit) == activatable
        and all(
            state_by_unit[unit].get("active") is False
            and state_by_unit[unit].get("enabled") is False
            for unit in activatable
        )
    )

    if not authority_safe:
        status = ActivationReviewStatus.AUTHORITY_UNSAFE
    elif not checklist_safe:
        status = ActivationReviewStatus.CHECKLIST_BLOCKED
    elif not attestation_safe:
        status = ActivationReviewStatus.INSTALLATION_ATTESTATION_MISSING_OR_INVALID
    elif not software_safe:
        status = ActivationReviewStatus.SOFTWARE_DRIFT
    elif not unit_safe:
        status = ActivationReviewStatus.UNIT_DRIFT
    elif not service_state_safe:
        status = ActivationReviewStatus.SERVICE_STATE_UNSAFE
    else:
        status = ActivationReviewStatus.READY_FOR_EXPLICIT_ACTIVATION_REVIEW

    ready = status == ActivationReviewStatus.READY_FOR_EXPLICIT_ACTIVATION_REVIEW
    activation_commands = _activation_commands(policy) if ready else []
    rollback_commands = _rollback_commands(policy) if ready else []
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-service-activation-review-v1",
        "generated_at": now.isoformat(),
        "status": status.value,
        "execution_checklist": {
            "safe": checklist_safe,
            "sha256": execution_checklist_sha256,
            "age_seconds": checklist_age,
            "status": execution_checklist.get("status"),
        },
        "installation_attestation": {
            "safe": attestation_safe,
            "sha256": installation_attestation_sha256,
            "age_seconds": attestation_age,
            "status": installation_attestation.get("status"),
        },
        "software": {
            "safe": software_safe,
            "checklist_revision": checklist_revision,
            "attestation_revision": attestation_revision,
            "current_revision": current_revision,
        },
        "units": {"safe": unit_safe, "files": unit_rows},
        "service_state": {
            "safe": service_state_safe,
            "required_initial_state": "inactive_and_disabled",
            "services": list(state_by_unit.values()),
        },
        "activation_commands": activation_commands,
        "rollback_commands": rollback_commands,
        "activation_command_count": len(activation_commands),
        "rollback_command_count": len(rollback_commands),
        "exclusions": {
            "commands_invoked": False,
            "canonical_role_change_included": False,
            "local_service_stop_included": False,
            "data_copy_included": False,
            "secret_handling_included": False,
            "file_or_database_delete_included": False,
            "paper_or_real_order_authority_included": False,
        },
        "authority": {
            "safe": authority_safe,
            **{field: False for field in authority_fields},
        },
    }


def _activation_commands(policy: Mapping[str, Any]) -> list[dict[str, Any]]:
    commands: list[dict[str, Any]] = []
    sequence = 1
    for unit in policy["activation_order"]:
        for action, phase, privileged in (
            ("start", "MUTATING_ACTIVATION_REQUIRES_EXPLICIT_APPROVAL", True),
            ("is-active", "READ_ONLY_HEALTH_GATE", False),
            ("enable", "MUTATING_ACTIVATION_REQUIRES_EXPLICIT_APPROVAL", True),
            ("is-enabled", "READ_ONLY_POST_ACTIVATION_VERIFY", False),
        ):
            argv = ["systemctl", action, unit]
            if privileged:
                argv.insert(0, "sudo")
            commands.append({
                "sequence": sequence,
                "id": f"{action.upper().replace('-', '_')}_{unit.upper().replace('.', '_').replace('-', '_')}",
                "phase": phase,
                "argv": argv,
                "executed": False,
            })
            sequence += 1
    return commands


def _rollback_commands(policy: Mapping[str, Any]) -> list[dict[str, Any]]:
    commands: list[dict[str, Any]] = []
    sequence = 1
    for unit in policy["rollback_order"]:
        for action in ("stop", "disable"):
            commands.append({
                "sequence": sequence,
                "id": f"ROLLBACK_{action.upper()}_{unit.upper().replace('.', '_').replace('-', '_')}",
                "phase": "MUTATING_ROLLBACK_REQUIRES_EXPLICIT_APPROVAL",
                "argv": ["sudo", "systemctl", action, unit],
                "executed": False,
                "preserves_data": True,
            })
            sequence += 1
    return commands


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1 or policy.get("policy_version") != "vps-staging-service-activation-review-v1":
        raise ValueError("unexpected activation review policy")
    if policy.get("authority") != "PREPARED_ONLY_ACTIVATION_AND_ROLLBACK_REVIEW":
        raise ValueError("activation review must remain prepared-only")
    installed = policy.get("installed_units")
    activation = policy.get("activation_order")
    rollback = policy.get("rollback_order")
    if not isinstance(installed, list) or len(installed) != 4:
        raise ValueError("exactly four installed units are required")
    units: list[str] = []
    targets: list[str] = []
    for item in installed:
        if not isinstance(item, Mapping):
            raise ValueError("installed unit entry must be an object")
        unit = item.get("unit")
        target = item.get("target")
        if not isinstance(unit, str) or _UNIT.fullmatch(unit) is None:
            raise ValueError("invalid systemd unit")
        if target != f"/etc/systemd/system/{unit}":
            raise ValueError("unit target must be exact")
        units.append(unit)
        targets.append(target)
    expected_activation = [
        "ict-derivatives-sidecar.service",
        "ict-forward-shadow.service",
        "ict-derivative-observability.timer",
    ]
    if activation != expected_activation:
        raise ValueError("activation order must match the frozen safe order")
    if not isinstance(rollback, list) or rollback != list(reversed(activation)):
        raise ValueError("rollback order must reverse activation order")
    if len(set(units)) != len(units) or len(set(targets)) != len(targets):
        raise ValueError("units and targets must be unique")
    for field in ("maximum_input_age_seconds", "maximum_future_skew_seconds"):
        value = policy.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{field} must be non-negative")
    for field in (
        "commands_executed", "service_activation_authorized",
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


def _fresh(age: float | None, policy: Mapping[str, Any]) -> bool:
    return bool(
        age is not None
        and -policy["maximum_future_skew_seconds"]
        <= age
        <= policy["maximum_input_age_seconds"]
    )


def _age_seconds(now: datetime, value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return (now - _utc(parsed)).total_seconds()
    except (ValueError, TypeError):
        return None


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("timestamp must use UTC")
    return value
