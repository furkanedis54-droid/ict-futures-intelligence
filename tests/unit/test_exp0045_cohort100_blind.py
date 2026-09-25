from copy import deepcopy
import json

from scripts.validate_exp0045_cohort100_blind import (
    CONTRACT_PATH,
    REPORT_PATH,
    validate,
)


def _documents():
    return (
        json.loads(CONTRACT_PATH.read_text(encoding="utf-8")),
        json.loads(REPORT_PATH.read_text(encoding="utf-8")),
    )


def test_committed_report_is_reconciled_prefix_stable_and_outcome_blind():
    contract, report = _documents()
    assert all(validate(contract, report).values())
    assert report["status"] == "BLIND_FEASIBILITY_BLOCKED"
    assert report["sample_preflight"]["development"]["count"] == 6
    assert report["sample_preflight"]["held_out"]["count"] == 10


def test_validator_rejects_hidden_outcome_access_or_prefix_rewrite():
    contract, report = _documents()
    changed = deepcopy(report)
    changed["outcomes_accessed"] = True
    changed["prefix_audit"][0]["exact_match"] = False
    checks = validate(contract, changed)
    assert checks["counts_geometry_only_no_outcomes"] is False
    assert checks["all_real_prefixes_match"] is False


def test_validator_rejects_funnel_geometry_or_control_drift():
    contract, report = _documents()
    changed = deepcopy(report)
    changed["aggregate"]["funnel"]["POST_SLIPPAGE_RR_ELIGIBLE_PLANS"] += 1
    changed["aggregate"]["geometry"]["raw_rr"]["count"] += 1
    changed["aggregate"]["controls"]["SPANS_DAILY_EQUILIBRIUM"] += 1
    checks = validate(contract, changed)
    assert checks["touch_rejection_and_geometry_reconcile"] is False
    assert checks["geometry_counts_reconcile"] is False
    assert checks["control_counts_reconcile"] is False


def test_validator_rejects_sample_gate_or_reproducibility_rewrite():
    contract, report = _documents()
    changed = deepcopy(report)
    changed["sample_preflight"]["checks"]["development_count"] = True
    changed["reproducibility"]["git_dirty"] = True
    checks = validate(contract, changed)
    assert checks["sample_checks_recompute"] is False
    assert checks["clean_reproducible_source_commit"] is False
