from copy import deepcopy
import json
from pathlib import Path

from scripts.run_research_trial_ledger import evaluate


LEDGER = {
    "selection_families": [
        {
            "family_id": "FAMILY",
            "experiments": [
                {
                    "experiment_id": "EXP-1",
                    "candidate_configurations": 3,
                    "descriptive_questions": 0,
                    "evidence_state": "OBSERVED",
                },
                {
                    "experiment_id": "EXP-2",
                    "candidate_configurations": 0,
                    "descriptive_questions": 2,
                    "evidence_state": "PREREGISTERED_FORWARD",
                },
            ],
        }
    ],
    "non_selection_experiments": [
        {"experiment_id": "EXP-3", "role": "FOUNDATION_AUDIT"}
    ],
}


def test_complete_ledger_counts_observed_and_planned_search_separately() -> None:
    report = evaluate({"EXP-1", "EXP-2", "EXP-3"}, deepcopy(LEDGER))

    assert report["status"] == "SELECTION_RISK_ACCOUNTING_READY_PBO_DEFERRED"
    assert report["totals"] == {
        "observed_candidate_configurations": 3,
        "observed_descriptive_questions": 0,
        "planned_forward_candidate_configurations": 0,
        "planned_forward_descriptive_questions": 2,
        "planned_outcome_blind_candidate_configurations": 0,
        "planned_outcome_blind_descriptive_questions": 0,
    }
    assert report["pbo_estimate"] is None
    assert report["promotion_authorized"] is False
    assert all(report["checks"].values())


def test_missing_manifest_classification_fails_closed() -> None:
    report = evaluate(
        {"EXP-1", "EXP-2", "EXP-3", "EXP-4"}, deepcopy(LEDGER)
    )

    assert report["status"] == "TRIAL_LEDGER_INCOMPLETE"
    assert report["unclassified_experiments"] == ["EXP-4"]
    assert report["checks"]["every_manifest_classified"] is False


def test_duplicate_or_unknown_classification_is_visible() -> None:
    ledger = deepcopy(LEDGER)
    ledger["non_selection_experiments"].extend([
        {"experiment_id": "EXP-1", "role": "WRONG_DUPLICATE"},
        {"experiment_id": "EXP-9", "role": "UNKNOWN"},
    ])

    report = evaluate({"EXP-1", "EXP-2", "EXP-3"}, ledger)

    assert report["duplicate_classifications"] == ["EXP-1"]
    assert report["unknown_experiment_ids"] == ["EXP-9"]
    assert report["checks"]["no_duplicate_classifications"] is False
    assert report["checks"]["no_unknown_experiment_ids"] is False


def test_actual_ledger_classifies_every_manifest_and_counts_closed_trials() -> None:
    root = Path(__file__).resolve().parents[2]
    ledger = json.loads(
        (root / "experiments/EXP-0035-research-trial-ledger/trial_ledger.json").read_text(encoding="utf-8")
    )
    manifest_ids = {
        json.loads(path.read_text(encoding="utf-8"))["experiment_id"]
        for path in (root / "experiments").glob("*/manifest.json")
    }
    report = evaluate(manifest_ids, ledger)

    assert report["status"] == "SELECTION_RISK_ACCOUNTING_READY_PBO_DEFERRED"
    assert report["manifest_count"] == report["classified_count"] == 45
    assert report["totals"]["observed_candidate_configurations"] == 57
    assert report["totals"]["planned_outcome_blind_candidate_configurations"] == 1
