"""Validate the pre-outcome EXP-0038 experiment-family freeze."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/experiment_family_v1.json"


def validate() -> dict:
    value = json.loads(PATH.read_text(encoding="utf-8"))
    assert value["risk_package"] == "RA-03"
    assert value["status"] == "FROZEN_BEFORE_OUTCOME_ACCESS"
    assert value["authority"] == "OFFLINE_EXPERIMENT_DESIGN_ONLY"
    assert value["unit_of_analysis"]["maximum_observation_per_arm_per_opportunity"] == 1
    assert value["unit_of_analysis"]["plan_variants_are_independent_samples"] is False
    routes = value["route_arms"]
    targets = value["target_arms_r"]
    assert routes == [
        "WICK_REJECTION_5M",
        "WICK_REJECTION_15M",
        "CHOCH_5M",
        "CHOCH_1M_LEGACY",
        "CONTROLLED_UNION",
    ]
    assert targets == ["2", "3"]
    assert value["primary_trial_cells"] == len(routes) * len(targets) == 10
    assert value["multiplicity_and_dependence"]["confirmatory_family_size"] == 10
    assert value["multiplicity_and_dependence"]["familywise_method"] == "HOLM_STEP_DOWN"
    assert value["multiplicity_and_dependence"]["embargo"] == "7_CALENDAR_DAYS_BETWEEN_CHRONOLOGICAL_FOLDS"
    assert value["clock_policy"]["dr_idr_selection_authorized"] is False
    assert value["population"]["quality_labels_are_gates"] is False
    assert value["interaction_policy"]["fvg_and_order_block_are_votes"] is False
    assert value["interaction_policy"]["later_layer_may_override_earlier_veto"] is False
    assert value["next_gate"] == "RA-04_EXECUTABLE_OOS_PROTOCOL"
    assert any("No outcome or PnL" in item for item in value["prohibitions"])
    for relative in value["inputs"].values():
        assert (ROOT / relative).is_file()
    return {
        "status": "VALID",
        "sha256": hashlib.sha256(PATH.read_bytes()).hexdigest(),
        "primary_trial_cells": value["primary_trial_cells"],
        "next_gate": value["next_gate"],
    }


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
