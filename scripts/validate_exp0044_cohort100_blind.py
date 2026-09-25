"""Validate EXP-0044's persisted outcome-blind cohort report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.run_pending_order_lifecycle_ablation import sha256


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0044-d1-external-liquidity-reversal-charter"
CONTRACT_PATH = DIRECTORY / "cohort_100_blind_contract_v1.json"
REPORT_PATH = DIRECTORY / "cohort_100_blind_report_v1.json"


def validate(contract: dict[str, Any], report: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    funnel = report["aggregate"]["funnel"]
    lifecycle = report["aggregate"]["lifecycles"]
    checks = report["sample_preflight"]["checks"]
    pins = report["input_hashes"]
    rows = report["symbols"]
    overlap_pins = contract["overlap_source_pins"]
    development = report["sample_preflight"]["development"]
    held_out = report["sample_preflight"]["held_out"]
    reversal_failures = (
        lifecycle.get("FOUR_HOUR_ANCHOR_UNAVAILABLE", 0)
        + lifecycle.get("DAILY_DIRECTION_CHANGED_BEFORE_CONFIRMATION", 0)
        + lifecycle.get("RAID_EXTREME_INVALIDATED_BEFORE_CONFIRMATION", 0)
        + lifecycle.get("FOUR_HOUR_REVERSAL_BREAK_ABSENT", 0)
        + lifecycle.get("PENDING_FOUR_HOUR_REVERSAL", 0)
    )
    entry_lifecycles = sum(
        lifecycle.get(name, 0)
        for name in (
            "DATA_UNAVAILABLE",
            "DAILY_DIRECTION_CHANGED_BEFORE_ENTRY",
            "RAID_EXTREME_INVALIDATED",
            "H1_FVG_FULLY_MITIGATED",
            "OPPOSING_DAILY_DESTINATION_UNAVAILABLE",
            "CONFIRMATION_GEOMETRY_INVALID",
            "INSUFFICIENT_NET_TARGET_ROOM",
            "TOUCHED_WITHOUT_REJECTION",
            "THESIS_EXPIRED",
            "PENDING_AFTER_TOUCH",
            "PENDING_UNTOUCHED",
            "ENTRY_CONFIRMED",
        )
    )
    h1_confirmations = sum(
        lifecycle.get(name, 0)
        for name in (
            "OPPOSING_DAILY_DESTINATION_UNAVAILABLE",
            "CONFIRMATION_GEOMETRY_INVALID",
            "INSUFFICIENT_NET_TARGET_ROOM",
            "ENTRY_CONFIRMED",
        )
    )
    gates = contract["sample_gates_for_later_protocol"]
    expected_checks = {
        "development_count": development["count"] >= gates["development_post_slippage_rr_eligible_plans_gte"],
        "development_symbols": development["symbol_count"] >= gates["development_symbol_count_gte"],
        "development_concentration": development["maximum_single_symbol_share"] is not None and development["maximum_single_symbol_share"] <= float(gates["development_max_single_symbol_share_lte"]),
        "held_out_count": held_out["count"] >= gates["held_out_post_slippage_rr_eligible_plans_gte"],
        "held_out_symbols": held_out["symbol_count"] >= gates["held_out_symbol_count_gte"],
        "held_out_concentration": held_out["maximum_single_symbol_share"] is not None and held_out["maximum_single_symbol_share"] <= float(gates["held_out_max_single_symbol_share_lte"]),
        "prefix_invariance": len(report["prefix_audit"]) == 6 and all(item["exact_match"] for item in report["prefix_audit"]),
        "no_missing_hourly_intervals": sum(item["missing_intervals"] for item in rows) == 0,
    }
    geometry = report["aggregate"]["geometry"]
    return {
        "contract_hash_matches_report": sha256(CONTRACT_PATH) == pins["contract"],
        "source_hash_matches_contract_and_report": sha256(root / contract["source_manifest"]["path"]) == contract["source_manifest"]["sha256"] == pins["source_manifest"],
        "semantics_hash_matches_contract_and_report": sha256(root / contract["causal_semantics"]["path"]) == contract["causal_semantics"]["sha256"] == pins["causal_semantics"],
        "runner_hash_matches_report": sha256(root / "scripts/run_exp0044_cohort100_blind.py") == pins["runner"],
        "overlap_hashes_match": all(sha256(root / pin["path"]) == pin["sha256"] == pins["overlap_sources"][name] for name, pin in overlap_pins.items()),
        "exact_100_symbol_ranked_cohort": len(rows) == 100 and [item["rank"] for item in rows] == list(range(1, 101)) and len({item["symbol"] for item in rows}) == 100,
        "partition_is_80_20": sum(item["partition"] == "DEVELOPMENT" for item in rows) == 80 and sum(item["partition"] == "HELD_OUT" for item in rows) == 20,
        "level_and_direction_funnel_reconciles": funnel["RAW_DAILY_LEVELS"] == funnel["FIRST_RAIDS"] + lifecycle["UNRAIDED_BY_WINDOW"] and funnel["FIRST_RAIDS"] == funnel["DIRECTION_OWNED_FIRST_RAIDS"] + lifecycle["DAILY_DIRECTION_MISMATCH"] + lifecycle["DAILY_DIRECTION_UNAVAILABLE"],
        "reclaim_funnel_reconciles": funnel["DIRECTION_OWNED_FIRST_RAIDS"] == funnel["FOUR_HOUR_RECLAIMS"] + lifecycle["FOUR_HOUR_ACCEPTANCE_NOT_REVERSAL"] + lifecycle["FOUR_HOUR_CLOSE_AT_LEVEL_AMBIGUOUS"],
        "reversal_funnel_reconciles": funnel["FOUR_HOUR_RECLAIMS"] == funnel["FOUR_HOUR_REVERSAL_CONFIRMATIONS"] + reversal_failures,
        "h1_ownership_reconciles": funnel["FOUR_HOUR_REVERSAL_CONFIRMATIONS"] == funnel["OWNED_H1_FVGS"] + lifecycle["H1_FVG_OWNERSHIP_UNAVAILABLE"] and funnel["OWNED_H1_FVGS"] == entry_lifecycles,
        "entry_and_geometry_reconcile": funnel["H1_ENTRY_CONFIRMATIONS"] == h1_confirmations and funnel["STRUCTURALLY_VALID_PLANS"] == lifecycle.get("INSUFFICIENT_NET_TARGET_ROOM", 0) + lifecycle.get("ENTRY_CONFIRMED", 0) and funnel["POST_SLIPPAGE_RR_ELIGIBLE_PLANS"] == lifecycle["ENTRY_CONFIRMED"] == sum(item["post_slippage_rr_eligible_plans"] for item in rows),
        "geometry_counts_reconcile": all(item["count"] == funnel["STRUCTURALLY_VALID_PLANS"] for item in geometry.values()),
        "sample_checks_recompute": checks == expected_checks,
        "status_matches_gate_result": (report["status"] == "BLIND_FEASIBILITY_PASSED") == all(checks.values()),
        "all_real_prefixes_match": len(report["prefix_audit"]) == 6 and all(item["exact_match"] and item["prefix_terminal_facts"] == item["full_terminal_facts"] for item in report["prefix_audit"]),
        "overlap_tags_do_not_change_eligibility": report["overlap_coverage"]["eligibility_changed_by_tag"] is False,
        "counts_geometry_only_no_outcomes": report["counts_and_geometry_only"] is True and report["outcomes_accessed"] is False,
        "all_authority_closed": not any(report["authority"].values()),
    }


def main() -> int:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    checks = validate(contract, report)
    if not all(checks.values()):
        raise ValueError(f"EXP-0044 blind feasibility invalid: {checks}")
    print(json.dumps({"status": "VALID_OUTCOME_BLIND_100_SYMBOL_FEASIBILITY", "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
