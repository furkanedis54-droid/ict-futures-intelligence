from copy import deepcopy
import json

from scripts.validate_exp0042_mechanism_identity import CONTRACT_PATH, MANIFEST_PATH, ROOT, validate


def _documents():
    return (
        json.loads(MANIFEST_PATH.read_text(encoding="utf-8")),
        json.loads(CONTRACT_PATH.read_text(encoding="utf-8")),
    )


def test_actual_charter_is_distinct_bounded_and_outcome_blind():
    manifest, contract = _documents()
    checks = validate(manifest, contract, ROOT)
    assert all(checks.values())
    assert contract["identity_event"]["external_sweep_required"] is False
    assert contract["identity_event"]["external_breakout_acceptance_required"] is False
    assert contract["falsification_and_nulls"]["maximum_primary_candidate_configurations"] == 1
    assert contract["outcomes_accessed"] is False


def test_charter_fails_if_overlap_can_be_selected_by_outcome():
    manifest, contract = _documents()
    changed = deepcopy(contract)
    changed["novelty_matrix"]["OVERLAP_POLICY"] = "Choose whichever overlap wins."
    assert validate(manifest, changed, ROOT)["overlap_is_measured_not_mined"] is False


def test_charter_fails_if_runtime_authority_opens():
    manifest, contract = _documents()
    changed = deepcopy(contract)
    changed["runtime_change_authorized"] = True
    assert validate(manifest, changed, ROOT)["all_authority_closed"] is False
