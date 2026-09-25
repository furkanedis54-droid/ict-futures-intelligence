from copy import deepcopy
import json

from scripts.validate_exp0042_cohort100_blind import (
    CONTRACT_PATH,
    REPORT_PATH,
    validate,
)


def _documents():
    return (
        json.loads(CONTRACT_PATH.read_text(encoding="utf-8")),
        json.loads(REPORT_PATH.read_text(encoding="utf-8")),
    )


def test_committed_report_is_reconciled_prefix_stable_and_outcome_blind() -> None:
    contract, report = _documents()
    assert all(validate(contract, report).values())
    assert report["status"] == "BLIND_FEASIBILITY_PASSED"
    assert report["sample_preflight"]["development"]["count"] >= 30
    assert report["sample_preflight"]["held_out"]["count"] >= 20


def test_validator_rejects_hidden_outcome_access() -> None:
    contract, report = _documents()
    changed = deepcopy(report)
    changed["outcomes_accessed"] = True
    assert validate(contract, changed)["counts_only_no_outcomes"] is False


def test_validator_rejects_future_suffix_mismatch() -> None:
    contract, report = _documents()
    changed = deepcopy(report)
    changed["prefix_audit"][0]["exact_match"] = False
    assert validate(contract, changed)["all_real_prefixes_match"] is False


def test_validator_rejects_candidate_count_drift() -> None:
    contract, report = _documents()
    changed = deepcopy(report)
    changed["aggregate"]["lifecycles"]["CONFIRMED"] += 1
    assert validate(contract, changed)["confirmed_reconciles"] is False
