from copy import deepcopy
import json

from scripts.validate_exp0045_cohort100_protocol import CONTRACT_PATH, validate


def _contract():
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def test_blind_protocol_is_hash_pinned_outcome_blind_and_authority_closed():
    assert all(validate(_contract()).values())


def test_protocol_rejects_outcome_executed_state_or_runtime_authority():
    changed = deepcopy(_contract())
    changed["outcomes_accessed"] = True
    changed["annotation_executed"] = True
    changed["runtime_change_authorized"] = True
    checks = validate(changed)
    assert checks["outcomes_closed"] is False
    assert checks["exact_write_once_annotation_authorized_not_executed"] is False
    assert checks["runtime_authority_closed"] is False


def test_protocol_rejects_payoff_sample_or_partition_drift():
    changed = deepcopy(_contract())
    changed["geometry"]["minimum_live_rr"] = "1.0"
    changed["sample_gates_for_later_outcome_protocol"]["development_post_slippage_rr_eligible_plans_gte"] = 1
    changed["partition_rule"]["uses_candidate_counts"] = True
    checks = validate(changed)
    assert checks["payoff_gate_is_frozen"] is False
    assert checks["sample_gates_match_charter"] is False
    assert checks["partition_is_frozen_80_20"] is False


def test_protocol_requires_single_reconciled_funnel_unit_and_non_promoting_controls():
    changed = deepcopy(_contract())
    changed["funnel_unit"]["unit"] = "MIXED_STAGE_UNITS"
    changed["funnel_unit"]["terminal_reconciliation"] = "OPTIONAL"
    changed["negative_controls"]["policy"] = "MAY_REPLACE_PRIMARY"
    checks = validate(changed)
    assert checks["single_monotone_funnel_unit"] is False
    assert checks["terminal_reconciliation_required"] is False
    assert checks["controls_cannot_replace_primary"] is False
