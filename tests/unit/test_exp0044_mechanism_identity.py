from copy import deepcopy
import json

from scripts.validate_exp0044_mechanism_identity import (
    CONTRACT_PATH,
    MANIFEST_PATH,
    ROOT,
    validate,
)


def _documents():
    return (
        json.loads(MANIFEST_PATH.read_text(encoding="utf-8")),
        json.loads(CONTRACT_PATH.read_text(encoding="utf-8")),
    )


def test_actual_charter_is_single_outcome_blind_and_geometry_gated():
    manifest, contract = _documents()
    checks = validate(manifest, contract, ROOT)
    assert all(checks.values())
    assert contract["outcomes_accessed"] is False
    assert contract["initial_execution_control"]["entry_route_variants"] == 1


def test_charter_fails_if_payoff_supply_is_replaced_by_confirmation_count():
    manifest, contract = _documents()
    changed = deepcopy(contract)
    changed["payoff_geometry_preflight"]["minimum_for_later_outcome_protocol"]["development_post_slippage_rr_eligible_plans"] = 0
    assert validate(manifest, changed, ROOT)["supply_gates_include_executable_geometry"] is False


def test_charter_fails_if_runtime_authority_opens():
    manifest, contract = _documents()
    changed = deepcopy(contract)
    changed["runtime_change_authorized"] = True
    assert validate(manifest, changed, ROOT)["all_authority_closed"] is False
