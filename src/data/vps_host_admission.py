"""Pure, fail-closed VPS host admission evaluation."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any


class VpsAdmissionStatus(StrEnum):
    READY_FOR_STAGING_INSTALL_REVIEW = "READY_FOR_STAGING_INSTALL_REVIEW"
    PLATFORM_BLOCKED = "PLATFORM_BLOCKED"
    HOST_CAPACITY_BLOCKED = "HOST_CAPACITY_BLOCKED"
    SOFTWARE_STATE_BLOCKED = "SOFTWARE_STATE_BLOCKED"
    AUTHORITY_UNSAFE = "AUTHORITY_UNSAFE"


def evaluate_vps_host_admission(
    *,
    host: Mapping[str, Any],
    software: Mapping[str, Any],
    authority_flags: Mapping[str, Any],
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Evaluate a prospective host without granting install/start authority."""
    _utc(generated_at)
    _validate_policy(policy)

    allowed_os = policy["allowed_operating_systems"]
    os_id = host.get("os_id")
    os_version = host.get("os_version")
    platform_checks = {
        "operating_system": (
            isinstance(os_id, str)
            and isinstance(os_version, str)
            and os_id in allowed_os
            and os_version in allowed_os[os_id]
        ),
        "architecture": host.get("architecture") in policy["allowed_architectures"],
        "timezone": host.get("timezone") in policy["required_timezone_values"],
        "ntp_synchronized": host.get("ntp_synchronized") is True,
    }
    platform_safe = all(platform_checks.values())

    capacity_checks = {
        "logical_cpu": _integer_at_least(
            host.get("logical_cpu_count"), policy["minimum_logical_cpu_count"]
        ),
        "total_memory": _integer_at_least(
            host.get("total_memory_bytes"), policy["minimum_total_memory_bytes"]
        ),
        "available_memory": _integer_at_least(
            host.get("available_memory_bytes"),
            policy["minimum_available_memory_bytes"],
        ),
        "free_disk": _integer_at_least(
            host.get("disk_free_bytes"), policy["minimum_free_disk_bytes"]
        ),
    }
    capacity_safe = all(capacity_checks.values())

    python_version = software.get("python_version")
    minimum_python = tuple(policy["minimum_python_version"])
    python_safe = (
        isinstance(python_version, Sequence)
        and not isinstance(python_version, (str, bytes))
        and len(python_version) >= 2
        and all(isinstance(value, int) for value in python_version[:2])
        and tuple(python_version[:2]) >= minimum_python
    )
    missing_paths = software.get("missing_required_paths")
    if not isinstance(missing_paths, list) or not all(
        isinstance(value, str) for value in missing_paths
    ):
        raise ValueError("missing_required_paths must be a string list")
    software_checks = {
        "python_version": python_safe,
        "expected_branch": software.get("branch") == policy["expected_branch"],
        "clean_worktree": (
            software.get("worktree_clean") is True
            if policy["require_clean_worktree"]
            else True
        ),
        "head_matches_origin": (
            software.get("head_matches_origin") is True
            if policy["require_head_matches_origin"]
            else True
        ),
        "required_paths": not missing_paths,
    }
    software_safe = all(software_checks.values())

    expected_authority = {
        "installation_authorized": False,
        "service_start_authorized": False,
        "data_migration_authorized": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }
    authority_checks = {
        key: policy.get(key) is expected and authority_flags.get(key) is expected
        for key, expected in expected_authority.items()
    }
    authority_safe = all(authority_checks.values())

    if not authority_safe:
        status = VpsAdmissionStatus.AUTHORITY_UNSAFE
    elif not platform_safe:
        status = VpsAdmissionStatus.PLATFORM_BLOCKED
    elif not capacity_safe:
        status = VpsAdmissionStatus.HOST_CAPACITY_BLOCKED
    elif not software_safe:
        status = VpsAdmissionStatus.SOFTWARE_STATE_BLOCKED
    else:
        status = VpsAdmissionStatus.READY_FOR_STAGING_INSTALL_REVIEW

    return {
        "schema_version": 1,
        "policy_version": "vps-host-admission-v1",
        "generated_at": generated_at.isoformat(),
        "status": status.value,
        "platform": {"safe": platform_safe, "checks": platform_checks},
        "capacity": {"safe": capacity_safe, "checks": capacity_checks},
        "software": {
            "safe": software_safe,
            "checks": software_checks,
            "branch": software.get("branch"),
            "head": software.get("head"),
            "origin_head": software.get("origin_head"),
            "missing_required_paths": missing_paths,
        },
        "authority": {
            "safe": authority_safe,
            "checks": authority_checks,
            **expected_authority,
        },
    }


def _integer_at_least(value: Any, minimum: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1:
        raise ValueError("unexpected VPS admission schema_version")
    if policy.get("policy_version") != "vps-host-admission-v1":
        raise ValueError("unexpected VPS admission policy_version")
    if policy.get("authority") != "READ_ONLY_VPS_ADMISSION_AUDIT":
        raise ValueError("VPS admission must remain read only")
    if not isinstance(policy.get("allowed_operating_systems"), Mapping):
        raise ValueError("allowed_operating_systems must be a mapping")
    for field in (
        "installation_authorized",
        "service_start_authorized",
        "data_migration_authorized",
        "strategy_decisions_changed",
        "paper_orders",
        "real_orders",
    ):
        if policy.get(field) is not False:
            raise ValueError(f"{field} must remain false")
    for field in (
        "minimum_logical_cpu_count",
        "minimum_total_memory_bytes",
        "minimum_available_memory_bytes",
        "minimum_free_disk_bytes",
    ):
        if not _integer_at_least(policy.get(field), 1):
            raise ValueError(f"{field} must be a positive integer")


def _utc(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("generated_at must use UTC")
