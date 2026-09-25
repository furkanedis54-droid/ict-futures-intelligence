from copy import deepcopy
import json

from scripts.validate_exp0044_cohort100_protocol import CONTRACT_PATH, validate


def _contract():
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def test_blind_protocol_is_hash_pinned_outcome_blind_and_authority_closed():
    assert all(validate(_contract()).values())


def test_protocol_rejects_outcome_or_runtime_authority():
    changed = deepcopy(_contract())
    changed["outcomes_accessed"] = True
    changed["runtime_change_authorized"] = True
    checks = validate(changed)
    assert checks["outcomes_closed"] is False
    assert checks["runtime_authority_closed"] is False


def test_protocol_rejects_payoff_or_sample_gate_drift():
    changed = deepcopy(_contract())
    changed["geometry"]["minimum_live_rr"] = "1.0"
    changed["sample_gates_for_later_protocol"]["development_post_slippage_rr_eligible_plans_gte"] = 1
    checks = validate(changed)
    assert checks["payoff_gate_is_frozen"] is False
    assert checks["sample_gates_match_charter"] is False
