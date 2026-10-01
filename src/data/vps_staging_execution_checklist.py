"""Pure prepared-only command checklist for reviewed VPS staging installs."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from enum import StrEnum
import re
from typing import Any


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_USER = re.compile(r"^[a-z_][a-z0-9_-]{0,31}$")


class ChecklistStatus(StrEnum):
    READY_FOR_EXPLICIT_COMMAND_REVIEW = "READY_FOR_EXPLICIT_COMMAND_REVIEW"
    AUTHORITY_UNSAFE = "AUTHORITY_UNSAFE"
    INSTALL_PLAN_BLOCKED = "INSTALL_PLAN_BLOCKED"
    SOFTWARE_DRIFT = "SOFTWARE_DRIFT"
    SOURCE_DRIFT = "SOURCE_DRIFT"


def build_execution_checklist(
    *,
    install_plan: Mapping[str, Any],
    install_plan_sha256: str,
    current_revision: str,
    current_sources: Sequence[Mapping[str, Any]],
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Return argv arrays only; never execute, install, enable, or start."""
    now = _utc(generated_at)
    _validate_policy(policy)
    authority_fields = (
        "installation_authorized", "commands_executed",
        "daemon_reload_performed", "service_enable_authorized",
        "service_start_authorized", "data_migration_authorized",
        "strategy_decisions_changed", "paper_orders", "real_orders",
    )
    authority_safe = all(policy.get(field) is False for field in authority_fields)
    plan_time = _parse_utc(install_plan.get("generated_at"))
    age = (now - plan_time).total_seconds()
    plan_authority = install_plan.get("authority", {})
    plan_safe = bool(
        install_plan.get("schema_version") == 1
        and install_plan.get("policy_version") == "vps-staging-install-plan-v1"
        and install_plan.get("status") == policy["required_install_plan_status"]
        and -policy["maximum_future_skew_seconds"]
        <= age
        <= policy["maximum_install_plan_age_seconds"]
        and isinstance(install_plan_sha256, str)
        and _SHA256.fullmatch(install_plan_sha256) is not None
        and isinstance(plan_authority, Mapping)
        and plan_authority.get("safe") is True
        and all(plan_authority.get(field) is False for field in (
            "installation_authorized", "service_start_authorized",
            "data_migration_authorized", "daemon_reload_performed",
            "strategy_decisions_changed", "paper_orders", "real_orders",
        ))
    )
    plan_revision = _nested(install_plan, "software", "head")
    software_safe = bool(
        isinstance(current_revision, str)
        and _REVISION.fullmatch(current_revision) is not None
        and plan_revision == current_revision
        and _nested(install_plan, "software", "safe") is True
    )
    planned_files = _nested(install_plan, "source_bundle", "files")
    current_by_source = {
        item.get("source"): item for item in current_sources
        if isinstance(item, Mapping) and isinstance(item.get("source"), str)
    }
    source_rows: list[dict[str, Any]] = []
    if isinstance(planned_files, list):
        for planned in planned_files:
            current = current_by_source.get(planned.get("source"), {})
            source_rows.append({
                "source": planned.get("source"),
                "target": planned.get("target"),
                "mode": planned.get("mode"),
                "planned_sha256": planned.get("sha256"),
                "current_sha256": current.get("sha256"),
                "exists": current.get("exists") is True,
                "matches": bool(
                    current.get("exists") is True
                    and current.get("sha256") == planned.get("sha256")
                    and isinstance(planned.get("sha256"), str)
                    and _SHA256.fullmatch(planned["sha256"]) is not None
                ),
            })
    source_safe = bool(
        _nested(install_plan, "source_bundle", "safe") is True
        and source_rows
        and len(source_rows) == len(current_by_source)
        and all(row["matches"] for row in source_rows)
    )
    staging = install_plan.get("staging", {})
    application_root = staging.get("application_root")
    service_user = staging.get("service_user")
    identity_safe = bool(
        isinstance(application_root, str)
        and application_root == "/opt/ict-futures-intelligence"
        and isinstance(service_user, str)
        and _USER.fullmatch(service_user) is not None
    )
    if not authority_safe:
        status = ChecklistStatus.AUTHORITY_UNSAFE
    elif not plan_safe or not identity_safe:
        status = ChecklistStatus.INSTALL_PLAN_BLOCKED
    elif not software_safe:
        status = ChecklistStatus.SOFTWARE_DRIFT
    elif not source_safe:
        status = ChecklistStatus.SOURCE_DRIFT
    else:
        status = ChecklistStatus.READY_FOR_EXPLICIT_COMMAND_REVIEW
    commands = (
        _commands(application_root, service_user, source_rows)
        if status == ChecklistStatus.READY_FOR_EXPLICIT_COMMAND_REVIEW
        else []
    )
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-execution-checklist-v1",
        "generated_at": now.isoformat(),
        "status": status.value,
        "install_plan": {
            "safe": plan_safe,
            "sha256": install_plan_sha256,
            "age_seconds": age,
            "status": install_plan.get("status"),
        },
        "software": {
            "safe": software_safe,
            "plan_revision": plan_revision,
            "current_revision": current_revision,
        },
        "sources": {"safe": source_safe, "files": source_rows},
        "commands": commands,
        "command_count": len(commands),
        "exclusions": {
            "service_enable_commands_included": False,
            "service_start_commands_included": False,
            "data_copy_commands_included": False,
            "secret_commands_included": False,
            "rollback_or_delete_commands_included": False,
        },
        "authority": {
            "safe": authority_safe,
            **{field: False for field in authority_fields},
        },
    }


def _commands(
    application_root: str, service_user: str, files: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    commands: list[dict[str, Any]] = [
        {
            "id": "CHECK_SERVICE_ACCOUNT",
            "phase": "READ_ONLY_PREFLIGHT",
            "argv": ["id", service_user],
            "privileged": False,
            "executed": False,
        },
        {
            "id": "CREATE_SERVICE_ACCOUNT_IF_REVIEWED_ABSENT",
            "phase": "MUTATING_INSTALL_REQUIRES_EXPLICIT_APPROVAL",
            "argv": [
                "sudo", "useradd", "--system", "--home-dir", application_root,
                "--shell", "/usr/sbin/nologin", service_user,
            ],
            "privileged": True,
            "executed": False,
        },
        {
            "id": "CREATE_APPLICATION_ROOT",
            "phase": "MUTATING_INSTALL_REQUIRES_EXPLICIT_APPROVAL",
            "argv": [
                "sudo", "install", "-d", "-o", service_user, "-g", service_user,
                "-m", "0750", application_root,
            ],
            "privileged": True,
            "executed": False,
        },
    ]
    for index, row in enumerate(files, 1):
        commands.append({
            "id": f"INSTALL_SYSTEMD_UNIT_{index}",
            "phase": "MUTATING_INSTALL_REQUIRES_EXPLICIT_APPROVAL",
            "argv": [
                "sudo", "install", "-o", "root", "-g", "root", "-m",
                row["mode"], f"{application_root}/{row['source']}", row["target"],
            ],
            "source_sha256": row["planned_sha256"],
            "privileged": True,
            "executed": False,
        })
    targets = [row["target"] for row in files]
    commands.extend([
        {
            "id": "VERIFY_SYSTEMD_UNITS",
            "phase": "READ_ONLY_POST_INSTALL_VERIFY",
            "argv": ["sudo", "systemd-analyze", "verify", *targets],
            "privileged": True,
            "executed": False,
        },
        {
            "id": "RELOAD_SYSTEMD_MANAGER",
            "phase": "MUTATING_INSTALL_REQUIRES_EXPLICIT_APPROVAL",
            "argv": ["sudo", "systemctl", "daemon-reload"],
            "privileged": True,
            "executed": False,
        },
    ])
    return commands


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1 or policy.get("policy_version") != "vps-staging-execution-checklist-v1":
        raise ValueError("unexpected checklist policy")
    if policy.get("authority") != "PREPARED_ONLY_COMMAND_CHECKLIST":
        raise ValueError("checklist must remain prepared-only")
    for field in ("maximum_install_plan_age_seconds", "maximum_future_skew_seconds"):
        if not isinstance(policy.get(field), int) or isinstance(policy[field], bool) or policy[field] < 0:
            raise ValueError(f"{field} must be non-negative")
    for field in (
        "installation_authorized", "commands_executed", "daemon_reload_performed",
        "service_enable_authorized", "service_start_authorized",
        "data_migration_authorized", "strategy_decisions_changed", "paper_orders",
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


def _parse_utc(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("install plan timestamp is missing")
    return _utc(datetime.fromisoformat(value.replace("Z", "+00:00")))


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("timestamp must use UTC")
    return value
