"""Validate the outcome-blind EXP-0042 mechanism charter."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0042-d1-fvg-rebalance-charter"
MANIFEST_PATH = DIRECTORY / "manifest.json"
CONTRACT_PATH = DIRECTORY / "mechanism_identity_v1.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(manifest: dict[str, Any], contract: dict[str, Any], root: Path) -> dict[str, bool]:
    pins_match = all(sha256(root / item["path"]) == item["sha256"] for item in contract["source_pins"].values())
    novelty = contract["novelty_matrix"]
    premortem = contract["architectural_premortem"]
    gates = contract["ordered_gates"]
    authority = [
        contract["outcomes_accessed"], contract["implementation_authorized"],
        contract["promotion_authorized"], contract["runtime_change_authorized"],
        contract["live_order_authorized"],
        manifest["implementation_authorized"], manifest["baseline_change_authorized"],
        manifest["forward_shadow_change_authorized"], manifest["production_authorized"],
        manifest["live_order_authorized"],
    ]
    lifecycle_valid = (
        manifest["status"] == "PREOUTCOME_IMPLEMENTATION_SEALED_AWAITING_USER_REVIEW"
        and manifest["outcomes_accessed"] is False
    ) or (
        manifest["status"] == "OOS_REPLAY_COMPLETE_INCONCLUSIVE"
        and manifest["outcomes_accessed"] is True
        and manifest["held_out_accessed"] is False
        and (root / manifest["oos_replay_report"]).is_file()
    )
    return {
        "manifest_contract_match": manifest["contract"].endswith(CONTRACT_PATH.name),
        "identity_match": manifest["nominated_identity"] == contract["research_identity"],
        "source_hashes_match": pins_match,
        "single_primary_candidate": contract["falsification_and_nulls"]["maximum_primary_candidate_configurations"] == 1,
        "causal_thesis_complete": len(contract["causal_thesis"]) == 7,
        "incumbent_separation_explicit": "INCUMBENT_SWEEP_RECLAIM" in novelty,
        "intraday_separation_explicit": "EXP0038_LONDON_ASIA_REVERSAL" in novelty,
        "exp0040_separation_explicit": "EXP0040_BREAKOUT_RETEST" in novelty,
        "overlap_is_measured_not_mined": "tagged and counted before outcomes" in novelty["OVERLAP_POLICY"],
        "supportive_families_not_hard_gates": not set(contract["supportive_only_families"]) & set(contract["minimum_identity_gates"]),
        "premortem_complete": set(premortem) == {"causality", "data", "execution", "statistics", "portfolio_and_complexity", "operations"},
        "supply_gates_registered": contract["expected_supply_contract"]["minimum_for_later_protocol"]["development_confirmations"] == 30,
        "falsification_registered": len(contract["falsification_and_nulls"]["mechanism_falsifiers"]) >= 6,
        "reason_attribution_registered": len(contract["reason_codes"]) >= 12,
        "semantics_precede_annotation": gates.index("CAUSAL_SEMANTICS_V1") < gates.index("OUTCOME_BLIND_100_SYMBOL_FEASIBILITY"),
        "blind_feasibility_precedes_outcomes": gates.index("OUTCOME_BLIND_100_SYMBOL_FEASIBILITY") < gates.index("ONE_WRITE_ONCE_OUTCOME_REPLAY"),
        "interaction_precedes_baseline_change": gates.index("INTERACTION_SAFETY_BEFORE_SHARED_CAPITAL") < gates.index("USER_REVIEW_BEFORE_ANY_BASELINE_CHANGE"),
        "manifest_lifecycle_valid": lifecycle_valid,
        "all_authority_closed": not any(authority),
    }


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    checks = validate(manifest, contract, ROOT)
    if not all(checks.values()):
        raise ValueError(f"EXP-0042 charter invalid: {checks}")
    print(json.dumps({"status": "VALID_OUTCOME_BLIND_CHARTER", "identity": contract["research_identity"], "next_gate": manifest["next_gate"], "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
