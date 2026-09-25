"""Validate EXP-0045's persisted outcome-blind 100-symbol report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.run_exp0045_cohort100_blind import STAGES
from scripts.run_pending_order_lifecycle_ablation import sha256


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0045-d1-dealing-range-value-repricing-charter"
CONTRACT_PATH = DIRECTORY / "cohort_100_blind_contract_v1.json"
REPORT_PATH = DIRECTORY / "cohort_100_blind_report_v1.json"
RUNNER_PATH = ROOT / "scripts/run_exp0045_cohort100_blind.py"


def validate(
    contract: dict[str, Any], report: dict[str, Any], root: Path = ROOT
) -> dict[str, bool]:
    funnel = report["aggregate"]["funnel"]
    lifecycle = report["aggregate"]["lifecycles"]
    controls = report["aggregate"]["controls"]
    geometry = report["aggregate"]["geometry"]
    checks = report["sample_preflight"]["checks"]
    development = report["sample_preflight"]["development"]
    held_out = report["sample_preflight"]["held_out"]
    rows = report["symbols"]
    pins = report["input_hashes"]
    gates = contract["sample_gates_for_later_outcome_protocol"]
    stage_values = [funnel[stage] for stage in STAGES]
    entry_lifecycle_count = (
        sum(lifecycle.values())
        - lifecycle.get("4H_FVG_OWNERSHIP_UNAVAILABLE", 0)
        - lifecycle.get("PENDING_FVG_AVAILABILITY", 0)
        - lifecycle.get("WRONG_DAILY_VALUE_HALF", 0)
    )
    first_touch_count = sum(
        lifecycle.get(name, 0)
        for name in (
            "4H_FVG_FULLY_MITIGATED",
            "H1_REJECTION_NOT_CONFIRMED",
            "DAILY_EXTERNAL_DESTINATION_UNAVAILABLE",
            "CONFIRMATION_GEOMETRY_INVALID",
            "INSUFFICIENT_NET_TARGET_ROOM",
            "ENTRY_CONFIRMED",
        )
    )
    rejection_count = sum(
        lifecycle.get(name, 0)
        for name in (
            "DAILY_EXTERNAL_DESTINATION_UNAVAILABLE",
            "CONFIRMATION_GEOMETRY_INVALID",
            "INSUFFICIENT_NET_TARGET_ROOM",
            "ENTRY_CONFIRMED",
        )
    )
    expected_checks = {
        "development_count": development["count"] >= gates["development_post_slippage_rr_eligible_plans_gte"],
        "development_symbols": development["symbol_count"] >= gates["development_symbol_count_gte"],
        "development_concentration": development["maximum_single_symbol_share"] is not None and development["maximum_single_symbol_share"] <= float(gates["development_max_single_symbol_share_lte"]),
        "held_out_count": held_out["count"] >= gates["held_out_post_slippage_rr_eligible_plans_gte"],
        "held_out_symbols": held_out["symbol_count"] >= gates["held_out_symbol_count_gte"],
        "held_out_concentration": held_out["maximum_single_symbol_share"] is not None and held_out["maximum_single_symbol_share"] <= float(gates["held_out_max_single_symbol_share_lte"]),
        "funnel_monotone": all(right <= left for left, right in zip(stage_values, stage_values[1:])),
        "displacements_reconciled": sum(lifecycle.values()) == funnel[STAGES[2]],
        "primary_keys_unique": checks["primary_keys_unique"],
        "prefix_invariance": len(report["prefix_audit"]) == 6 and all(item["exact_match"] for item in report["prefix_audit"]),
        "prefix_comparable_facts_present": all(item["prefix_terminal_facts"] >= contract["prefix_audit"]["minimum_comparable_terminal_facts"] for item in report["prefix_audit"]),
        "no_missing_hourly_intervals": sum(item["missing_intervals"] for item in rows) == 0,
        "no_unattributed_pending_state": checks["no_unattributed_pending_state"],
    }
    overlap_pins = contract["overlap_source_pins"]
    return {
        "contract_hash_matches_report": sha256(CONTRACT_PATH) == pins["contract"],
        "source_hash_matches_contract_and_report": sha256(root / contract["source_manifest"]["path"]) == contract["source_manifest"]["sha256"] == pins["source_manifest"],
        "semantics_hash_matches_contract_and_report": sha256(root / contract["causal_semantics"]["path"]) == contract["causal_semantics"]["sha256"] == pins["causal_semantics"],
        "runner_hash_matches_report": sha256(RUNNER_PATH) == pins["runner"],
        "overlap_hashes_match": all(sha256(root / pin["path"]) == pin["sha256"] == pins["overlap_sources"][name] for name, pin in overlap_pins.items()),
        "exact_100_symbol_ranked_cohort": len(rows) == 100 and [item["rank"] for item in rows] == list(range(1, 101)) and len({item["symbol"] for item in rows}) == 100,
        "partition_is_80_20": sum(item["partition"] == "DEVELOPMENT" for item in rows) == 80 and sum(item["partition"] == "HELD_OUT" for item in rows) == 20,
        "funnel_is_monotone": all(right <= left for left, right in zip(stage_values, stage_values[1:])),
        "displacement_lifecycles_reconcile": sum(lifecycle.values()) == funnel[STAGES[2]],
        "ownership_and_value_location_reconcile": funnel[STAGES[2]] == funnel[STAGES[3]] + lifecycle.get("4H_FVG_OWNERSHIP_UNAVAILABLE", 0) + lifecycle.get("PENDING_FVG_AVAILABILITY", 0) and funnel[STAGES[3]] == funnel[STAGES[4]] + lifecycle.get("WRONG_DAILY_VALUE_HALF", 0),
        "entry_lifecycles_reconcile": entry_lifecycle_count == funnel[STAGES[4]],
        "touch_rejection_and_geometry_reconcile": first_touch_count == funnel[STAGES[5]] and rejection_count == funnel[STAGES[6]] and funnel[STAGES[7]] == lifecycle.get("INSUFFICIENT_NET_TARGET_ROOM", 0) + lifecycle.get("ENTRY_CONFIRMED", 0) and funnel[STAGES[8]] == lifecycle.get("ENTRY_CONFIRMED", 0),
        "control_counts_reconcile": sum(controls.values()) == lifecycle.get("WRONG_DAILY_VALUE_HALF", 0),
        "geometry_counts_reconcile": all(item["count"] == funnel[STAGES[7]] for item in geometry.values()),
        "symbol_rows_reconcile_total_eligible": sum(item["post_slippage_rr_eligible_plans"] for item in rows) == funnel[STAGES[8]],
        "sample_checks_recompute": checks == expected_checks,
        "status_matches_gate_result": (report["status"] == "BLIND_FEASIBILITY_PASSED") == all(checks.values()),
        "all_real_prefixes_match": len(report["prefix_audit"]) == 6 and all(item["exact_match"] and item["prefix_terminal_facts"] == item["full_terminal_facts"] for item in report["prefix_audit"]),
        "overlap_tags_do_not_change_eligibility": report["overlap_coverage"]["eligibility_changed_by_tag"] is False,
        "counts_geometry_only_no_outcomes": report["counts_and_geometry_only"] is True and report["outcomes_accessed"] is False,
        "clean_reproducible_source_commit": report["reproducibility"]["git_dirty"] is False and len(report["reproducibility"]["git_revision"]) == 40,
        "all_authority_closed": not any(report["authority"].values()),
    }


def main() -> int:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    checks = validate(contract, report)
    if not all(checks.values()):
        raise ValueError(f"EXP-0045 blind feasibility invalid: {checks}")
    print(json.dumps({"status": "VALID_OUTCOME_BLIND_100_SYMBOL_FEASIBILITY", "decision": report["status"], "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
