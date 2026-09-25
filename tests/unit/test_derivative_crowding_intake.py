from copy import deepcopy
import json

from scripts.validate_derivative_crowding_intake import INTAKE_PATH, validate


def _intake():
    return json.loads(INTAKE_PATH.read_text(encoding="utf-8"))


def test_intake_reserves_one_bounded_candidate_without_authority():
    assert all(validate(_intake()).values())


def test_intake_rejects_union_grid_or_extra_candidate():
    changed = deepcopy(_intake())
    changed["candidate_slot"]["slots_consumed"] = 2
    changed["branch_control"]["union_authorized"] = True
    changed["experiment_budget"]["parameter_grid_authorized"] = True
    checks = validate(changed)
    assert checks["single_user_slot_reserved"] is False
    assert checks["single_branch_no_union"] is False
    assert checks["bounded_controls"] is False


def test_intake_rejects_vendor_lock_premature_id_or_live_authority():
    changed = deepcopy(_intake())
    changed["experiment_id_assigned"] = True
    changed["data_contract"]["visivero_canonical_source_authorized"] = True
    changed["claim_boundaries"]["live_order_authorized"] = True
    checks = validate(changed)
    assert checks["no_premature_experiment_id"] is False
    assert checks["data_contract_not_vendor_locked"] is False
    assert checks["all_authority_closed"] is False
