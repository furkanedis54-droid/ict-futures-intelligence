"""Validate EXP-0042's persisted count-only 100-symbol feasibility report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

try:
    from scripts.run_pending_order_lifecycle_ablation import sha256
except ModuleNotFoundError:  # Direct ``python scripts/...`` execution.
    from run_pending_order_lifecycle_ablation import sha256


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0042-d1-fvg-rebalance-charter"
CONTRACT_PATH = DIRECTORY / "cohort_100_blind_contract_v1.json"
REPORT_PATH = DIRECTORY / "cohort_100_blind_report_v1.json"


def validate(contract: dict[str, Any], report: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    funnel = report["aggregate"]["funnel"]
    lifecycle = report["aggregate"]["lifecycles"]
    checks = report["sample_preflight"]["checks"]
    rows = report["symbols"]
    pins = report["input_hashes"]
    source = contract["source_manifest"]
    semantics = contract["causal_semantics"]
    exp0040 = contract["overlap_source_pins"]["exp0040_causal_semantics"]
    return {
        "contract_hash_matches_report": sha256(CONTRACT_PATH) == pins["contract"],
        "source_hash_matches_contract_and_report": sha256(root / source["path"]) == source["sha256"] == pins["source_manifest"],
        "semantics_hash_matches_contract_and_report": sha256(root / semantics["path"]) == semantics["sha256"] == pins["causal_semantics"],
        "overlap_source_hash_matches": sha256(root / exp0040["path"]) == exp0040["sha256"] == pins["exp0040_causal_semantics"],
        "runner_hash_matches_report": sha256(root / "scripts/run_exp0042_cohort100_blind.py") == pins["runner"],
        "exact_100_symbol_ranked_cohort": len(rows) == 100 and [item["rank"] for item in rows] == list(range(1, 101)) and len({item["symbol"] for item in rows}) == 100,
        "partition_is_80_20": sum(item["partition"] == "DEVELOPMENT" for item in rows) == 80 and sum(item["partition"] == "HELD_OUT" for item in rows) == 20,
        "fvg_ownership_reconciles": funnel["DAILY_FVG"] == funnel["OWNED_SAME_DIRECTION_DAILY_FVG"] + report["aggregate"]["reasons"]["DAILY_FVG_LEG_OWNERSHIP_AMBIGUOUS"],
        "touch_reconciles": funnel["OWNED_SAME_DIRECTION_DAILY_FVG"] == funnel["FIRST_TOUCH"] + lifecycle["UNTOUCHED_BY_WINDOW"] and funnel["FIRST_TOUCH"] == funnel["FIRST_PARTIAL_TOUCH"] + lifecycle["FULL_FIRST_TOUCH_INVALIDATED"],
        "partial_touch_lifecycle_reconciles": funnel["FIRST_PARTIAL_TOUCH"] == sum(value for key, value in lifecycle.items() if key != "FULL_FIRST_TOUCH_INVALIDATED" and key != "UNTOUCHED_BY_WINDOW"),
        "confirmed_reconciles": funnel["CONFIRMED"] == lifecycle["CONFIRMED"] == sum(item["confirmations"] for item in rows),
        "every_registered_gate_passes": all(checks.values()),
        "all_real_prefixes_match": len(report["prefix_audit"]) == 6 and all(item["exact_match"] and item["prefix_terminal_facts"] == item["full_terminal_facts"] for item in report["prefix_audit"]),
        "overlap_tags_do_not_change_eligibility": report["overlap_coverage"]["eligibility_changed_by_tag"] is False,
        "exp0038_coverage_limit_disclosed": report["overlap_coverage"]["exp0038"].startswith("NOT_EVENT_LEVEL_COMPARABLE"),
        "counts_only_no_outcomes": report["counts_only"] is True and report["outcomes_accessed"] is False,
        "all_authority_closed": not any(report["authority"].values()),
    }


def main() -> int:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    checks = validate(contract, report)
    if not all(checks.values()):
        raise ValueError(f"EXP-0042 blind feasibility invalid: {checks}")
    print(json.dumps({"status": "VALID_OUTCOME_BLIND_100_SYMBOL_FEASIBILITY", "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
