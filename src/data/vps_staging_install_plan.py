"""Pure evaluation for a hash-pinned, non-mutating VPS install plan."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from enum import StrEnum
import re
from typing import Any


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class StagingInstallPlanStatus(StrEnum):
    READY_FOR_EXPLICIT_INSTALL_REVIEW = "READY_FOR_EXPLICIT_INSTALL_REVIEW"
    ADMISSION_BLOCKED = "ADMISSION_BLOCKED"
    SOFTWARE_STATE_BLOCKED = "SOFTWARE_STATE_BLOCKED"
    SOURCE_BUNDLE_BLOCKED = "SOURCE_BUNDLE_BLOCKED"
    AUTHORITY_UNSAFE = "AUTHORITY_UNSAFE"


def evaluate_staging_install_plan(
    *,
    admission: Mapping[str, Any],
    software: Mapping[str, Any],
    source_files: Sequence[Mapping[str, Any]],
    authority_flags: Mapping[str, Any],
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Build a review manifest; never copy files or invoke systemd."""
    now = _utc(generated_at)
    _validate_policy(policy)

    admission_time = _utc_string(admission.get("generated_at"))
    age_seconds = (now - admission_time).total_seconds()
    admission_authority = admission.get("authority")
    admission_checks = {
        "schema": admission.get("schema_version") == 1,
        "policy": admission.get("policy_version") == "vps-host-admission-v1",
        "required_status": admission.get("status")
        == policy["required_admission_status"],
        "fresh": -policy["maximum_future_skew_seconds"]
        <= age_seconds
        <= policy["maximum_admission_age_seconds"],
        "authority_safe": isinstance(admission_authority, Mapping)
        and admission_authority.get("safe") is True
        and admission_authority.get("installation_authorized") is False
        and admission_authority.get("service_start_authorized") is False
        and admission_authority.get("data_migration_authorized") is False
        and admission_authority.get("paper_orders") is False
        and admission_authority.get("real_orders") is False,
    }
    admission_safe = all(admission_checks.values())

    admission_software = admission.get("software")
    admission_head = (
        admission_software.get("head")
        if isinstance(admission_software, Mapping)
        else None
    )
    software_checks = {
        "expected_branch": software.get("branch") == policy["expected_branch"],
        "clean_worktree": software.get("worktree_clean") is True,
        "head_matches_origin": software.get("head_matches_origin") is True,
        "admission_head_matches": bool(admission_head)
        and admission_head == software.get("head"),
    }
    software_safe = all(software_checks.values())

    configured_files = policy["files"]
    actual_by_source = {
        item.get("source"): item
        for item in source_files
        if isinstance(item, Mapping) and isinstance(item.get("source"), str)
    }
    file_rows: list[dict[str, Any]] = []
    for expected in configured_files:
        actual = actual_by_source.get(expected["source"], {})
        sha256 = actual.get("sha256")
        file_rows.append(
            {
                "source": expected["source"],
                "target": expected["target"],
                "mode": expected["mode"],
                "exists": actual.get("exists") is True,
                "sha256": sha256,
                "hash_valid": isinstance(sha256, str)
                and _SHA256.fullmatch(sha256) is not None,
            }
        )
    source_checks = {
        "exact_source_set": set(actual_by_source)
        == {item["source"] for item in configured_files},
        "all_exist": all(row["exists"] for row in file_rows),
        "all_hashes_valid": all(row["hash_valid"] for row in file_rows),
        "unique_targets": len({row["target"] for row in file_rows})
        == len(file_rows),
    }
    source_safe = all(source_checks.values())

    authority_fields = (
        "installation_authorized",
        "service_start_authorized",
        "data_migration_authorized",
        "daemon_reload_performed",
        "strategy_decisions_changed",
        "paper_orders",
        "real_orders",
    )
    authority_checks = {
        field: policy.get(field) is False and authority_flags.get(field) is False
        for field in authority_fields
    }
    authority_safe = all(authority_checks.values())

    if not authority_safe:
        status = StagingInstallPlanStatus.AUTHORITY_UNSAFE
    elif not admission_safe:
        status = StagingInstallPlanStatus.ADMISSION_BLOCKED
    elif not software_safe:
        status = StagingInstallPlanStatus.SOFTWARE_STATE_BLOCKED
    elif not source_safe:
        status = StagingInstallPlanStatus.SOURCE_BUNDLE_BLOCKED
    else:
        status = StagingInstallPlanStatus.READY_FOR_EXPLICIT_INSTALL_REVIEW

    return {
        "schema_version": 1,
        "policy_version": "vps-staging-install-plan-v1",
        "generated_at": now.isoformat(),
        "status": status.value,
        "admission": {
            "safe": admission_safe,
            "checks": admission_checks,
            "age_seconds": age_seconds,
            "host_report_status": admission.get("status"),
        },
        "software": {
            "safe": software_safe,
            "checks": software_checks,
            "branch": software.get("branch"),
            "head": software.get("head"),
            "origin_head": software.get("origin_head"),
        },
        "source_bundle": {
            "safe": source_safe,
            "checks": source_checks,
            "files": file_rows,
        },
        "staging": {
            "application_root": policy["application_root"],
            "service_user": policy["service_user"],
        },
        "authority": {
            "safe": authority_safe,
            "checks": authority_checks,
            **{field: False for field in authority_fields},
        },
    }


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1:
        raise ValueError("unexpected staging plan schema_version")
    if policy.get("policy_version") != "vps-staging-install-plan-v1":
        raise ValueError("unexpected staging plan policy_version")
    if policy.get("authority") != "READ_ONLY_STAGING_INSTALL_PLAN":
        raise ValueError("staging install plan must remain read only")
    files = policy.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("files must be a non-empty list")
    sources: list[str] = []
    targets: list[str] = []
    for item in files:
        if not isinstance(item, Mapping):
            raise ValueError("file entry must be an object")
        source = item.get("source")
        target = item.get("target")
        if not isinstance(source, str) or not source.startswith("deploy/systemd/"):
            raise ValueError("source must stay under deploy/systemd")
        if not isinstance(target, str) or not target.startswith("/etc/systemd/system/"):
            raise ValueError("target must stay under /etc/systemd/system")
        if item.get("mode") != "0644":
            raise ValueError("systemd unit mode must be 0644")
        sources.append(source)
        targets.append(target)
    if len(set(sources)) != len(sources) or len(set(targets)) != len(targets):
        raise ValueError("file sources and targets must be unique")
    for field in (
        "maximum_admission_age_seconds",
        "maximum_future_skew_seconds",
    ):
        value = policy.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{field} must be a non-negative integer")
    for field in (
        "installation_authorized",
        "service_start_authorized",
        "data_migration_authorized",
        "daemon_reload_performed",
        "strategy_decisions_changed",
        "paper_orders",
        "real_orders",
    ):
        if policy.get(field) is not False:
            raise ValueError(f"{field} must remain false")


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("generated_at must use UTC")
    return value


def _utc_string(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("admission generated_at must be a timestamp")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return _utc(parsed)
