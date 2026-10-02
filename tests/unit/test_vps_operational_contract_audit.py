from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from data.vps_operational_contract_audit import evaluate_operational_contracts


ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 10, 2, 20, 0, tzinfo=timezone.utc)


def load(path: str) -> dict:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def audit_policy() -> dict:
    return load("configs/operations/vps_operational_contract_audit_v1.json")


def policies() -> dict[str, dict]:
    config = audit_policy()
    values = [load(path) for path in config["policy_paths"]]
    return {value["policy_version"]: value for value in values}


def evaluate(values=None, config=None) -> dict:
    return evaluate_operational_contracts(
        policies=values or policies(),
        audit_policy=config or audit_policy(),
        generated_at=NOW,
    )


def test_real_policy_chain_passes_all_attributed_checks() -> None:
    result = evaluate()
    assert result["status"] == "PASS"
    assert result["blockers"] == []
    assert len(result["checks"]) == 13
    assert all(result["checks"].values())
    assert result["authority"]["changes_runtime"] is False


@pytest.mark.parametrize(
    ("version", "field", "value", "blocker"),
    [
        (
            "vps-staging-pair-v1", "vps_post_activation_health_path",
            "artifacts/vps/wrong.json", "install_to_activation_hash_chain",
        ),
        (
            "vps-staging-window-v1", "window_seconds", 3600,
            "window_duration_consistent",
        ),
        (
            "vps-staging-comparison-v1", "required_derivative_live_panels", 575,
            "panel_math_consistent",
        ),
        (
            "vps-staging-evidence-v1", "expected_htf_symbol_count", 99,
            "universe_consistent",
        ),
        (
            "vps-staging-service-activation-review-v1",
            "data_migration_authorized", True, "authority_fail_closed",
        ),
    ],
)
def test_cross_contract_drift_fails_with_attributed_blocker(
    version: str, field: str, value, blocker: str,
) -> None:
    changed = deepcopy(policies())
    changed[version][field] = value
    result = evaluate(changed)
    assert result["status"] == "FAIL"
    assert blocker in result["blockers"]


def test_service_order_cannot_drift_independently() -> None:
    changed = deepcopy(policies())
    activation = changed["vps-staging-service-activation-review-v1"]
    activation["activation_order"] = list(reversed(activation["activation_order"]))
    result = evaluate(changed)
    assert result["status"] == "FAIL"
    assert "activation_rollback_order_safe" in result["blockers"]


def test_audit_itself_cannot_gain_mutating_authority() -> None:
    unsafe = audit_policy()
    unsafe["service_mutation_authorized"] = True
    with pytest.raises(ValueError, match="service_mutation_authorized"):
        evaluate(config=unsafe)
