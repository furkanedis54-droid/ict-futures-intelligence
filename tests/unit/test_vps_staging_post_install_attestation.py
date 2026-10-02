from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from data.vps_staging_post_install_attestation import evaluate_post_install_attestation


UTC = timezone.utc
NOW = datetime(2026, 10, 2, 16, 0, tzinfo=UTC)
REVISION = "a" * 40
CHECKLIST_HASH = hashlib.sha256(b"checklist").hexdigest()
UNITS = (
    ("ict-forward-shadow.service", "1" * 64, True),
    ("ict-derivatives-sidecar.service", "2" * 64, True),
    ("ict-derivative-observability.service", "3" * 64, False),
    ("ict-derivative-observability.timer", "4" * 64, True),
)


def policy() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-post-install-attestation-v1",
        "authority": "READ_ONLY_POST_INSTALL_ATTESTATION",
        "required_checklist_status": "READY_FOR_EXPLICIT_COMMAND_REVIEW",
        "maximum_checklist_age_seconds": 900,
        "maximum_future_skew_seconds": 60,
        "units": [
            {
                "unit": unit,
                "target": f"/etc/systemd/system/{unit}",
                "activatable": activatable,
            }
            for unit, _digest, activatable in UNITS
        ],
        "commands_executed": False,
        "installation_authorized": False,
        "service_activation_authorized": False,
        "canonical_role_change_authorized": False,
        "local_service_stop_authorized": False,
        "data_migration_authorized": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def checklist() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-execution-checklist-v1",
        "generated_at": (NOW - timedelta(minutes=2)).isoformat(),
        "status": "READY_FOR_EXPLICIT_COMMAND_REVIEW",
        "software": {"current_revision": REVISION},
        "sources": {
            "files": [
                {
                    "target": f"/etc/systemd/system/{unit}",
                    "planned_sha256": digest,
                }
                for unit, digest, _activatable in UNITS
            ],
        },
        "authority": {
            "safe": True,
            "commands_executed": False,
            "service_enable_authorized": False,
            "service_start_authorized": False,
            "data_migration_authorized": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def installed() -> list[dict]:
    return [
        {
            "target": f"/etc/systemd/system/{unit}",
            "exists": True,
            "sha256": digest,
        }
        for unit, digest, _activatable in UNITS
    ]


def systemd() -> dict:
    return {
        "verify_return_code": 0,
        "manager_reload_required": False,
        "services": [
            {"unit": unit, "active": False, "enabled": False}
            for unit, _digest, activatable in UNITS if activatable
        ],
    }


def build(**overrides) -> dict:
    arguments = {
        "execution_checklist": checklist(),
        "execution_checklist_sha256": CHECKLIST_HASH,
        "current_revision": REVISION,
        "platform_evidence": {
            "system": "Linux",
            "systemd_available": True,
            "systemctl_available": True,
        },
        "installed_units": installed(),
        "systemd_evidence": systemd(),
        "policy": policy(),
        "generated_at": NOW,
    }
    arguments.update(overrides)
    return evaluate_post_install_attestation(**arguments)


def test_ready_attestation_is_observation_only_and_activation_compatible() -> None:
    result = build()
    assert result["status"] == "INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW"
    assert result["installation_completed"] is True
    assert result["execution_checklist_sha256"] == CHECKLIST_HASH
    assert result["systemd"]["manager_reload_required"] is False
    assert result["authority"]["service_activation_authorized"] is False
    assert result["observations_only"]["mutating_commands_invoked"] is False


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        ("platform", "PLATFORM_BLOCKED"),
        ("checklist", "CHECKLIST_BLOCKED"),
        ("stale", "CHECKLIST_BLOCKED"),
        ("revision", "SOFTWARE_DRIFT"),
        ("missing_unit", "UNIT_INSTALLATION_INVALID"),
        ("hash", "UNIT_INSTALLATION_INVALID"),
        ("verify", "SYSTEMD_VERIFICATION_FAILED"),
        ("reload", "SYSTEMD_VERIFICATION_FAILED"),
        ("active", "SERVICE_STATE_UNSAFE"),
        ("enabled", "SERVICE_STATE_UNSAFE"),
    ],
)
def test_fail_closed_statuses(mutation: str, expected: str) -> None:
    current_checklist = checklist()
    current_platform = {"system": "Linux", "systemd_available": True, "systemctl_available": True}
    current_units = installed()
    current_systemd = systemd()
    revision = REVISION
    if mutation == "platform":
        current_platform["system"] = "Windows"
    elif mutation == "checklist":
        current_checklist["status"] = "INSTALL_PLAN_BLOCKED"
    elif mutation == "stale":
        current_checklist["generated_at"] = (NOW - timedelta(minutes=16)).isoformat()
    elif mutation == "revision":
        revision = "b" * 40
    elif mutation == "missing_unit":
        current_units.pop()
    elif mutation == "hash":
        current_units[0]["sha256"] = "f" * 64
    elif mutation == "verify":
        current_systemd["verify_return_code"] = 1
    elif mutation == "reload":
        current_systemd["manager_reload_required"] = True
    elif mutation == "active":
        current_systemd["services"][0]["active"] = True
    else:
        current_systemd["services"][0]["enabled"] = True
    result = build(
        execution_checklist=current_checklist,
        platform_evidence=current_platform,
        installed_units=current_units,
        systemd_evidence=current_systemd,
        current_revision=revision,
    )
    assert result["status"] == expected
    assert result["installation_completed"] is False


def test_authority_expansion_is_rejected() -> None:
    unsafe = policy()
    unsafe["service_activation_authorized"] = True
    with pytest.raises(ValueError, match="service_activation_authorized"):
        build(policy=unsafe)


def test_extra_unit_or_state_is_rejected() -> None:
    extra_units = installed() + [{
        "target": "/etc/systemd/system/extra.service", "exists": True, "sha256": "f" * 64,
    }]
    assert build(installed_units=extra_units)["status"] == "UNIT_INSTALLATION_INVALID"
    extra_state = systemd()
    extra_state["services"].append({"unit": "extra.service", "active": False, "enabled": False})
    assert build(systemd_evidence=extra_state)["status"] == "SERVICE_STATE_UNSAFE"


def test_bad_timestamp_fails_closed_without_exception() -> None:
    bad = checklist()
    bad["generated_at"] = "bad"
    assert build(execution_checklist=bad)["status"] == "CHECKLIST_BLOCKED"
