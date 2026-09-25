from copy import deepcopy
import json

from scripts.validate_exp0045_mechanism_identity import (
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


def test_actual_charter_is_single_symmetric_outcome_blind_and_geometry_gated():
    manifest, contract = _documents()
    assert all(validate(manifest, contract, ROOT).values())
    assert contract["outcomes_accessed"] is False
    assert contract["identity_event"]["long_short_symmetry_required"] is True


def test_charter_rejects_external_breakout_or_multiple_routes():
    manifest, contract = _documents()
    changed = deepcopy(contract)
    changed["identity_event"]["external_breakout_before_entry"] = "ALLOWED"
    changed["initial_execution_control"]["entry_route_variants"] = 2
    checks = validate(manifest, changed, ROOT)
    assert checks["external_breakout_forbidden"] is False
    assert checks["single_entry_route"] is False


def test_charter_rejects_payoff_supply_or_runtime_authority_drift():
    manifest, contract = _documents()
    changed = deepcopy(contract)
    changed["payoff_geometry_preflight"]["minimum_for_later_outcome_protocol"]["development_post_slippage_rr_eligible_plans"] = 1
    changed["runtime_change_authorized"] = True
    checks = validate(manifest, changed, ROOT)
    assert checks["supply_gates_include_executable_geometry"] is False
    assert checks["all_authority_closed"] is False
