"""Validate the bounded post-EXP-0045 mechanism-search budget review."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.run_pending_order_lifecycle_ablation import sha256


ROOT = Path(__file__).resolve().parents[1]
REVIEW_PATH = ROOT / "docs/MECHANISM_SEARCH_BUDGET_REVIEW.json"


def validate(review: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    pins = review["source_pins"]
    budget = review["next_cycle_budget"]
    claims = review["claim_boundaries"]
    diagnoses = review["family_diagnoses"]
    return {
        "source_hashes_match": all((root / pin["path"]).is_file() and sha256(root / pin["path"]) == pin["sha256"] for pin in pins.values()),
        "four_htf_families_reviewed": set(diagnoses) == {"EXP-0040", "EXP-0042", "EXP-0044", "EXP-0045"},
        "ledger_exposure_recorded": review["review_population"]["all_observed_candidate_configurations_in_ledger"] == 60 and review["review_population"]["open_outcome_blind_candidates"] == 0,
        "failure_classes_not_collapsed": len({item["terminal_class"] for item in diagnoses.values()}) == 4,
        "no_rescue_of_closed_families": all(item["rescue_forbidden"] for item in diagnoses.values()),
        "autonomous_search_paused": review["decision"] == "PAUSE_AUTONOMOUS_HTF_MECHANISM_NOMINATION" and budget["autonomous_agent_nominations"] == 0,
        "one_user_candidate_slot": budget["user_nominated_primary_candidate_slots"] == 1 and budget["primary_configurations_per_candidate"] == 1,
        "bounded_controls_no_grid_or_union": budget["maximum_falsification_controls"] <= 2 and budget["parameter_grid_authorized"] is False and budget["entry_union_authorized"] is False,
        "no_same_population_rescue": budget["same_population_rescue_authorized"] is False,
        "intake_is_mechanism_and_payoff_aware": len(review["proposal_intake_questions"]) == 6,
        "eight_conditional_gates": len(review["remaining_conditional_gates_before_limited_live_review"]) == 8,
        "all_authority_closed": not any(claims.values()),
    }


def main() -> int:
    review = json.loads(REVIEW_PATH.read_text(encoding="utf-8"))
    checks = validate(review)
    if not all(checks.values()):
        raise ValueError(f"mechanism-search budget review invalid: {checks}")
    print(json.dumps({"status": review["status"], "decision": review["decision"], "remaining_conditional_gates": len(review["remaining_conditional_gates_before_limited_live_review"]), "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
