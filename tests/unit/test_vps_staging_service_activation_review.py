from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from data.vps_staging_service_activation_review import build_service_activation_review


UTC = timezone.utc
NOW = datetime(2026, 10, 2, 15, 0, tzinfo=UTC)
REVISION = "a" * 40
CHECKLIST_HASH = hashlib.sha256(b"checklist").hexdigest()
ATTESTATION_HASH = hashlib.sha256(b"attestation").hexdigest()
UNITS = (
    ("ict-forward-shadow.service", "/etc/systemd/system/ict-forward-shadow.service", "1" * 64),
    ("ict-derivatives-sidecar.service", "/etc/systemd/system/ict-derivatives-sidecar.service", "2" * 64),
    ("ict-derivative-observability.service", "/etc/systemd/system/ict-derivative-observability.service", "3" * 64),
    ("ict-derivative-observability.timer", "/etc/systemd/system/ict-derivative-observability.timer", "4" * 64),
)
ACTIVATION = [
    "ict-derivatives-sidecar.service",
    "ict-forward-shadow.service",
    "ict-derivative-observability.timer",
]


def policy() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-service-activation-review-v1",
        "authority": "PREPARED_ONLY_ACTIVATION_AND_ROLLBACK_REVIEW",
        "required_checklist_status": "READY_FOR_EXPLICIT_COMMAND_REVIEW",
        "required_attestation_status": "INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW",
        "maximum_input_age_seconds": 900,
        "maximum_future_skew_seconds": 60,
        "installed_units": [
            {"unit": unit, "target": target} for unit, target, _digest in UNITS
        ],
        "activation_order": ACTIVATION,
        "rollback_order": list(reversed(ACTIVATION)),
        "commands_executed": False,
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
            "safe": True,
            "files": [
                {
                    "target": target,
                    "planned_sha256": digest,
                    "current_sha256": digest,
                    "matches": True,
                }
                for _unit, target, digest in UNITS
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


def attestation() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-installation-attestation-v1",
        "generated_at": (NOW - timedelta(minutes=1)).isoformat(),
        "status": "INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW",
        "installation_completed": True,
        "execution_checklist_sha256": CHECKLIST_HASH,
        "software_revision": REVISION,
        "installed_units": [
            {"target": target, "exists": True, "sha256": digest}
            for _unit, target, digest in UNITS
        ],
        "systemd": {
            "verify_passed": True,
            "manager_reload_required": False,
            "services": [
                {"unit": unit, "active": False, "enabled": False}
                for unit in ACTIVATION
            ],
        },
        "authority": {
            "safe": True,
            "service_activation_authorized": False,
            "canonical_role_change_authorized": False,
            "local_service_stop_authorized": False,
            "data_migration_authorized": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def build(**overrides) -> dict:
    arguments = {
        "execution_checklist": checklist(),
        "execution_checklist_sha256": CHECKLIST_HASH,
        "installation_attestation": attestation(),
        "installation_attestation_sha256": ATTESTATION_HASH,
        "current_revision": REVISION,
        "policy": policy(),
        "generated_at": NOW,
    }
    arguments.update(overrides)
    return build_service_activation_review(**arguments)


def test_ready_review_preserves_staged_activation_and_reverse_rollback_order() -> None:
    result = build()
    assert result["status"] == "READY_FOR_EXPLICIT_ACTIVATION_REVIEW"
    starts = [
        command["argv"][-1] for command in result["activation_commands"]
        if "start" in command["argv"]
    ]
    stops = [
        command["argv"][-1] for command in result["rollback_commands"]
        if "stop" in command["argv"]
    ]
    assert starts == ACTIVATION
    assert stops == list(reversed(ACTIVATION))
    assert result["activation_command_count"] == 12
    assert result["rollback_command_count"] == 6


def test_all_commands_are_structured_unexecuted_and_rollback_preserves_data() -> None:
    result = build()
    commands = result["activation_commands"] + result["rollback_commands"]
    assert all(isinstance(command["argv"], list) for command in commands)
    assert all(command["executed"] is False for command in commands)
    assert all(command["preserves_data"] is True for command in result["rollback_commands"])
    flattened = [token for command in commands for token in command["argv"]]
    assert "rm" not in flattened
    assert "cp" not in flattened
    assert all(value is False for value in result["exclusions"].values())


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        ("missing_attestation", "INSTALLATION_ATTESTATION_MISSING_OR_INVALID"),
        ("wrong_checklist_hash", "INSTALLATION_ATTESTATION_MISSING_OR_INVALID"),
        ("stale_checklist", "CHECKLIST_BLOCKED"),
        ("revision", "SOFTWARE_DRIFT"),
        ("unit_hash", "UNIT_DRIFT"),
        ("already_active", "SERVICE_STATE_UNSAFE"),
    ],
)
def test_blockers_are_attributed_and_emit_no_commands(
    mutation: str, expected: str
) -> None:
    current_checklist = checklist()
    current_attestation = attestation()
    revision = REVISION
    attestation_hash: str | None = ATTESTATION_HASH
    if mutation == "missing_attestation":
        current_attestation = {}
        attestation_hash = None
    elif mutation == "wrong_checklist_hash":
        current_attestation["execution_checklist_sha256"] = "f" * 64
    elif mutation == "stale_checklist":
        current_checklist["generated_at"] = (NOW - timedelta(minutes=16)).isoformat()
    elif mutation == "revision":
        revision = "b" * 40
    elif mutation == "unit_hash":
        current_attestation["installed_units"][0]["sha256"] = "f" * 64
    else:
        current_attestation["systemd"]["services"][0]["active"] = True
    result = build(
        execution_checklist=current_checklist,
        installation_attestation=current_attestation,
        installation_attestation_sha256=attestation_hash,
        current_revision=revision,
    )
    assert result["status"] == expected
    assert result["activation_commands"] == []
    assert result["rollback_commands"] == []


def test_authority_expansion_is_rejected() -> None:
    unsafe = policy()
    unsafe["service_activation_authorized"] = True
    with pytest.raises(ValueError, match="service_activation_authorized"):
        build(policy=unsafe)


def test_observability_service_is_installed_but_only_timer_is_activated() -> None:
    result = build()
    activated = {command["argv"][-1] for command in result["activation_commands"]}
    assert "ict-derivative-observability.timer" in activated
    assert "ict-derivative-observability.service" not in activated
    assert len(result["units"]["files"]) == 4


def test_malformed_or_future_inputs_fail_closed_without_exception() -> None:
    bad = checklist()
    bad["generated_at"] = "not-a-time"
    assert build(execution_checklist=bad)["status"] == "CHECKLIST_BLOCKED"
    future = attestation()
    future["generated_at"] = (NOW + timedelta(seconds=61)).isoformat()
    result = build(installation_attestation=future)
    assert result["status"] == "INSTALLATION_ATTESTATION_MISSING_OR_INVALID"


def test_policy_requires_rollback_to_reverse_activation() -> None:
    unsafe = policy()
    unsafe["rollback_order"] = ACTIVATION
    with pytest.raises(ValueError, match="reverse activation"):
        build(policy=unsafe)


def test_policy_rejects_reordered_activation() -> None:
    unsafe = policy()
    unsafe["activation_order"] = list(reversed(ACTIVATION))
    unsafe["rollback_order"] = ACTIVATION
    with pytest.raises(ValueError, match="frozen safe order"):
        build(policy=unsafe)
