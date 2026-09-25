"""Validate EXP-0042's frozen pre-outcome OOS protocol."""

from __future__ import annotations

from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0042-d1-fvg-rebalance-charter"
PROTOCOL_PATH = DIRECTORY / "oos_protocol_v1.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _time(value: str) -> datetime:
    result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if result.utcoffset() is None:
        raise ValueError("timestamp must be timezone aware")
    return result


def validate(protocol: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    windows = protocol["windows"]
    execution = protocol["execution_model"]
    costs = protocol["cost_model"]
    controls = protocol["negative_controls"]
    metrics = protocol["metrics_and_uncertainty"]
    access = protocol["sequential_access"]
    pins = protocol["source_pins"]
    return {
        "all_source_hashes_match": all(sha256(root / item["path"]) == item["sha256"] for item in pins.values()),
        "population_frozen_80_20": protocol["population"]["development_symbol_count"] == 80 and protocol["population"]["held_out_symbol_count"] == 20 and protocol["population"]["partition_change_after_outcomes"] is False,
        "outcome_buffer_is_720_hours": _time(windows["development_oos_entry_end_utc_exclusive"]) + timedelta(hours=windows["maximum_holding_hours"]) == _time(windows["outcome_observation_end_utc_exclusive"]),
        "sample_preflight_passed_without_outcomes": protocol["sample_preflight"]["all_registered_count_breadth_concentration_and_prefix_gates_pass"] is True and protocol["sample_preflight"]["price_results_accessed"] is False,
        "one_primary_observation_per_gap": protocol["primary_analysis_unit"]["maximum_observations_per_gap"] == 1 and protocol["primary_analysis_unit"]["non_confirmed_lifecycles_are_returns"] is False,
        "conservative_execution": execution["reference_entry"].endswith("IS_NOT_A_FILL") and execution["same_bar_stop_and_target"] == "STOP_FIRST" and execution["stop_gap_through"].startswith("ADVERSE_BAR_OPEN") and execution["mark_price_stop_emulated"] is False,
        "material_rr_veto_frozen": execution["minimum_live_rr_after_1x_entry_slippage"] == "1.5" and execution["rr_veto_is_preoutcome_and_inherited_from_EXISTING_COST_AWARE_POLICY"] is True,
        "cost_stress_and_funding_complete": costs["stress_multipliers"] == [1, 2, 3] and costs["funding"]["required"] is True and costs["funding"]["window"].startswith("ENTRY_EXCLUSIVE"),
        "controls_are_falsification_only": controls["stale_second_touch"]["selection_by_control_outcome"] is False and controls["matched_no_daily_fvg_location"]["selection_by_control_outcome"] is False and controls["stale_second_touch"]["eligibility_effect"] == "NONE" and controls["matched_no_daily_fvg_location"]["eligibility_effect"] == "NONE",
        "control_matching_cannot_look_forward": "strictly earlier" in controls["matched_no_daily_fvg_location"]["matching"],
        "clustered_uncertainty_frozen": metrics["bootstrap_replicates"] == 10000 and metrics["development_bootstrap_seed"] != metrics["held_out_bootstrap_seed"] and metrics["primary_metric"] == "MEAN_NET_R_AT_2X_COST",
        "development_and_heldout_gates_complete": set(protocol["gates"]) == {"development", "held_out"} and protocol["gates"]["development"]["minimum_distinct_executed_opportunities"] == 30 and protocol["gates"]["held_out"]["minimum_distinct_executed_opportunities"] == 20,
        "held_out_lock_is_fail_closed": access["development_loaded_and_evaluated_first"] is True and access["held_out_price_and_funding_files_loaded_only_if_development_passes_every_gate"] is True and access["held_out_reranking_or_subgroup_rescue"] is False,
        "decision_states_complete": set(protocol["decision_states"]) == {"ACCEPT_FOR_ISOLATED_FORWARD_SHADOW", "REJECT", "INCONCLUSIVE", "DEPENDENCY_BLOCKED"},
        "implementation_still_required": protocol["outcome_replay_authorized_after_validation"] is False and protocol["next_gate"] == "EXP0042_SEAL_REPLAY_IMPLEMENTATION_WITH_SYNTHETIC_TESTS",
        "all_authority_closed": protocol["outcomes_accessed"] is False and protocol["runtime_change_authorized"] is False and protocol["live_order_authorized"] is False,
    }


def main() -> int:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    checks = validate(protocol)
    if not all(checks.values()):
        raise ValueError(f"EXP-0042 OOS protocol invalid: {checks}")
    print(json.dumps({"status": "VALID_FROZEN_PREOUTCOME_PROTOCOL", "next_gate": protocol["next_gate"], "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
