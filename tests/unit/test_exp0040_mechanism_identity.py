from copy import deepcopy
import json

from scripts.validate_exp0040_mechanism_identity import (
    CONTRACT_PATH,
    MANIFEST_PATH,
    ROOT,
    validate,
)


def test_actual_charter_is_outcome_blind_distinct_and_fail_closed() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))

    checks = validate(manifest, contract, ROOT)

    assert all(checks.values())
    assert contract["identity_event"]["acceptance_rule"] == "CLOSE_BEYOND_LEVEL"
    assert contract["identity_event"]["reclaim_rule"] == "FORBIDDEN_AT_IDENTITY_EVENT"
    assert contract["initial_entry_control"]["alternative_routes_authorized"] is False
    assert contract["outcomes_accessed"] is False


def test_charter_fails_when_runtime_authority_is_opened() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    changed = deepcopy(contract)
    changed["runtime_change_authorized"] = True

    checks = validate(manifest, changed, ROOT)

    assert checks["all_authority_closed"] is False


def test_charter_fails_when_collision_no_longer_fails_closed() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    changed = deepcopy(contract)
    changed["separation_matrix"]["DUPLICATE_COLLISION"] = "choose the best outcome"

    checks = validate(manifest, changed, ROOT)

    assert checks["collision_fails_closed"] is False
