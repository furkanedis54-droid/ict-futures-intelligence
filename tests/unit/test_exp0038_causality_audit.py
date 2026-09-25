import json
from copy import deepcopy

from scripts.validate_exp0038_causality_audit import REPORT_PATH, evaluate


def test_committed_ra01_report_proves_prefix_invariance_and_stays_closed() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    result = evaluate(deepcopy(report))
    assert result["status"] == "RA_01_CAUSALITY_VALID"
    assert all(result["checks"].values())
    assert result["outcome_replay_authorized"] is False
    assert result["production_authorized"] is False


def test_ra01_validator_rejects_a_future_suffix_mismatch() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    report["comparisons"][0]["exact_match"] = False
    report["comparisons"][0]["mismatch_count"] = 1
    report["future_suffix_mismatch_count"] = 1
    result = evaluate(report)
    assert result["status"] == "RA_01_CAUSALITY_INVALID"
    assert result["checks"]["every_prefix_exactly_matches"] is False
