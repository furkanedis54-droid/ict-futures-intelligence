from copy import deepcopy
import json

from scripts.validate_derivative_crowding_semantics_and_data import (
    AUDIT_PATH,
    SEMANTICS_PATH,
    validate_audit,
    validate_semantics,
)


def _semantics():
    return json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))


def _audit():
    return json.loads(AUDIT_PATH.read_text(encoding="utf-8"))


def test_frozen_semantics_and_blocked_data_audit_are_valid():
    assert all(validate_semantics(_semantics()).values())
    assert all(validate_audit(_audit()).values())


def test_semantics_reject_union_quote_oi_gate_or_extra_controls():
    changed = deepcopy(_semantics())
    changed["branch"]["union_authorized"] = True
    changed["oi_buildup"]["quote_value_is_eligibility_input"] = True
    changed["falsification_controls"].append("THIRD_CONTROL")
    checks = validate_semantics(changed)
    assert checks["single_reversal_branch"] is False
    assert checks["contract_oi_not_quote_oi_gate"] is False
    assert checks["two_controls_only"] is False


def test_audit_rejects_cross_venue_substitution_or_sidecar_authority():
    changed = deepcopy(_audit())
    changed["public_probes"]["bybit_linear"][
        "authorized_as_binance_data_substitute"
    ] = True
    changed["sidecar_contract_minimum"]["strategy_decisions_changed"] = True
    changed["claim_boundaries"]["historical_replay_authorized"] = True
    checks = validate_audit(changed)
    assert checks["venue_mismatch_visible"] is False
    assert checks["sidecar_isolated_and_observation_only"] is False
    assert checks["audit_authority_closed"] is False
