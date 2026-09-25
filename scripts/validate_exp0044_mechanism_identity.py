"""Validate the outcome-blind EXP-0044 mechanism charter."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    from scripts.run_exp0042_oos_replay import sha256
except ModuleNotFoundError:
    from run_exp0042_oos_replay import sha256


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0044-d1-external-liquidity-reversal-charter"
MANIFEST_PATH = DIRECTORY / "manifest.json"
CONTRACT_PATH = DIRECTORY / "mechanism_identity_v1.json"


def validate(manifest: dict[str, Any], contract: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    novelty = contract["novelty_matrix"]
    geometry = contract["payoff_geometry_preflight"]
    authority = (
        contract["outcomes_accessed"], contract["implementation_authorized"],
        contract["promotion_authorized"], contract["runtime_change_authorized"],
        contract["live_order_authorized"], manifest["outcomes_accessed"],
        manifest["implementation_authorized"], manifest["baseline_change_authorized"],
        manifest["forward_shadow_change_authorized"], manifest["production_authorized"],
        manifest["live_order_authorized"],
    )
    return {
        "identity_match": manifest["nominated_identity"] == contract["research_identity"] == "D1_EXTERNAL_LIQUIDITY_REVERSAL",
        "source_hashes_match": all(
            (root / item["path"]).is_file() and sha256(root / item["path"]) == item["sha256"]
            for item in contract["source_pins"].values()
        ),
        "single_primary_candidate": manifest["primary_candidate_configurations"] == contract["falsification_and_nulls"]["maximum_primary_candidate_configurations"] == 1,
        "causal_thesis_complete": len(contract["causal_thesis"]) == 8,
        "daily_level_preexists": "confirmed and available" in contract["causal_thesis"][1],
        "reversal_is_identity": contract["identity_event"]["daily_direction_relationship"] == "OPPOSE_LATEST_CONFIRMED_DAILY_STRUCTURE",
        "structural_stop_and_causal_target": contract["initial_execution_control"]["stop"].startswith("BEYOND_ADVERSE_4H_RAID_EXTREME") and contract["initial_execution_control"]["target"].startswith("NEAREST_OPPOSING_CONFIRMED_DAILY_EXTERNAL_SWING"),
        "post_slippage_rr_frozen": contract["initial_execution_control"]["minimum_live_rr_after_1x_adverse_slippage"] == "1.5",
        "payoff_precedes_outcomes": geometry["computed_before_any_exit_or_return_outcome"] is True,
        "supply_gates_include_executable_geometry": geometry["minimum_for_later_outcome_protocol"]["development_post_slippage_rr_eligible_plans"] == 30 and geometry["minimum_for_later_outcome_protocol"]["held_out_post_slippage_rr_eligible_plans"] == 20,
        "deduplicated_supply": "One primary observation per raided Daily level" in geometry["anti_spam"],
        "prior_families_separated": set(novelty) == {"INCUMBENT_4H_SWEEP_RECLAIM", "EXP0038_LONDON_ASIA_REVERSAL", "EXP0040_BREAKOUT_RETEST_CONTINUATION", "EXP0042_DAILY_FVG_CONTINUATION", "OVERLAP_POLICY"},
        "supportive_not_identity": not set(contract["supportive_only_families"]) & set(contract["minimum_identity_gates"]),
        "premortem_complete": set(contract["architectural_premortem"]) == {"causality", "data", "execution", "statistics", "portfolio_and_complexity", "operations"},
        "semantics_before_annotation": contract["ordered_gates"].index("CAUSAL_SEMANTICS_V1") < contract["ordered_gates"].index("OUTCOME_BLIND_100_SYMBOL_FUNNEL_AND_PAYOFF_GEOMETRY"),
        "all_authority_closed": not any(authority),
    }


def main() -> int:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    checks = validate(manifest, contract)
    if not all(checks.values()):
        raise RuntimeError(f"EXP-0044 charter invalid: {checks}")
    print(json.dumps({
        "status": "VALID_OUTCOME_BLIND_CHARTER",
        "identity": contract["research_identity"],
        "next_gate": manifest["next_gate"],
        "checks": checks,
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
