from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from data.vps_staging_execution_checklist import build_execution_checklist


UTC = timezone.utc
NOW = datetime(2026, 10, 2, 12, 0, tzinfo=UTC)
REVISION = "a" * 40
FILES = (
    ("deploy/systemd/ict-forward-shadow.service", "/etc/systemd/system/ict-forward-shadow.service", "1" * 64),
    ("deploy/systemd/ict-derivatives-sidecar.service", "/etc/systemd/system/ict-derivatives-sidecar.service", "2" * 64),
    ("deploy/systemd/ict-derivative-observability.service", "/etc/systemd/system/ict-derivative-observability.service", "3" * 64),
    ("deploy/systemd/ict-derivative-observability.timer", "/etc/systemd/system/ict-derivative-observability.timer", "4" * 64),
)


def policy() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-execution-checklist-v1",
        "authority": "PREPARED_ONLY_COMMAND_CHECKLIST",
        "required_install_plan_status": "READY_FOR_EXPLICIT_INSTALL_REVIEW",
        "maximum_install_plan_age_seconds": 900,
        "maximum_future_skew_seconds": 60,
        "installation_authorized": False,
        "commands_executed": False,
        "daemon_reload_performed": False,
        "service_enable_authorized": False,
        "service_start_authorized": False,
        "data_migration_authorized": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def install_plan() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-install-plan-v1",
        "generated_at": (NOW - timedelta(minutes=1)).isoformat(),
        "status": "READY_FOR_EXPLICIT_INSTALL_REVIEW",
        "software": {"safe": True, "head": REVISION},
        "source_bundle": {
            "safe": True,
            "files": [
                {
                    "source": source, "target": target, "mode": "0644",
                    "exists": True, "hash_valid": True, "sha256": digest,
                }
                for source, target, digest in FILES
            ],
        },
        "staging": {
            "application_root": "/opt/ict-futures-intelligence",
            "service_user": "ictshadow",
        },
        "authority": {
            "safe": True,
            "installation_authorized": False,
            "service_start_authorized": False,
            "data_migration_authorized": False,
            "daemon_reload_performed": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def sources() -> list[dict]:
    return [
        {"source": source, "exists": True, "sha256": digest}
        for source, _target, digest in FILES
    ]


def build(**overrides) -> dict:
    arguments = {
        "install_plan": install_plan(),
        "install_plan_sha256": hashlib.sha256(b"plan").hexdigest(),
        "current_revision": REVISION,
        "current_sources": sources(),
        "policy": policy(),
        "generated_at": NOW,
    }
    arguments.update(overrides)
    return build_execution_checklist(**arguments)


def test_ready_checklist_contains_structured_unexecuted_argv_only() -> None:
    result = build()
    assert result["status"] == "READY_FOR_EXPLICIT_COMMAND_REVIEW"
    assert result["command_count"] == 9
    assert all(isinstance(command["argv"], list) for command in result["commands"])
    assert all(command["executed"] is False for command in result["commands"])
    assert result["authority"]["installation_authorized"] is False


def test_checklist_excludes_start_enable_data_and_delete_commands() -> None:
    result = build()
    flattened = [token for command in result["commands"] for token in command["argv"]]
    assert "start" not in flattened
    assert "enable" not in flattened
    assert "rm" not in flattened
    assert "cp" not in flattened
    assert all(value is False for value in result["exclusions"].values())


@pytest.mark.parametrize(
    ("mutation", "status"),
    [
        ("plan_status", "INSTALL_PLAN_BLOCKED"),
        ("stale", "INSTALL_PLAN_BLOCKED"),
        ("revision", "SOFTWARE_DRIFT"),
        ("source", "SOURCE_DRIFT"),
        ("identity", "INSTALL_PLAN_BLOCKED"),
    ],
)
def test_blockers_are_attributed_and_emit_no_commands(mutation: str, status: str) -> None:
    plan = install_plan()
    current = sources()
    revision = REVISION
    now = NOW
    if mutation == "plan_status":
        plan["status"] = "ADMISSION_BLOCKED"
    elif mutation == "stale":
        now = NOW + timedelta(minutes=16)
    elif mutation == "revision":
        revision = "b" * 40
    elif mutation == "source":
        current[0]["sha256"] = "f" * 64
    else:
        plan["staging"]["service_user"] = "Root;bad"
    result = build(
        install_plan=plan,
        current_sources=current,
        current_revision=revision,
        generated_at=now,
    )
    assert result["status"] == status
    assert result["commands"] == []


def test_plan_authority_expansion_blocks_commands() -> None:
    plan = install_plan()
    plan["authority"]["service_start_authorized"] = True
    result = build(install_plan=plan)
    assert result["status"] == "INSTALL_PLAN_BLOCKED"
    assert result["commands"] == []


def test_policy_authority_expansion_is_rejected() -> None:
    unsafe = policy()
    unsafe["commands_executed"] = True
    with pytest.raises(ValueError, match="commands_executed"):
        build(policy=unsafe)


def test_each_install_command_is_pinned_to_source_hash_and_target() -> None:
    result = build()
    installs = [
        item for item in result["commands"]
        if item["id"].startswith("INSTALL_SYSTEMD_UNIT_")
    ]
    assert [item["source_sha256"] for item in installs] == [row[2] for row in FILES]
    assert [item["argv"][-1] for item in installs] == [row[1] for row in FILES]


def test_future_plan_within_skew_is_allowed_but_excess_is_blocked() -> None:
    plan = install_plan()
    plan["generated_at"] = (NOW + timedelta(seconds=30)).isoformat()
    assert build(install_plan=plan)["status"] == "READY_FOR_EXPLICIT_COMMAND_REVIEW"
    plan["generated_at"] = (NOW + timedelta(seconds=61)).isoformat()
    assert build(install_plan=plan)["status"] == "INSTALL_PLAN_BLOCKED"


def test_duplicate_or_extra_current_source_blocks_exact_set() -> None:
    current = sources()
    current.append({"source": "deploy/systemd/extra.service", "exists": True, "sha256": "e" * 64})
    assert build(current_sources=current)["status"] == "SOURCE_DRIFT"
