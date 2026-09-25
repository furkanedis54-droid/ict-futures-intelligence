"""Validate the EXP-0044 pre-annotation blind protocol."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.run_pending_order_lifecycle_ablation import sha256


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0044-d1-external-liquidity-reversal-charter"
CONTRACT_PATH = DIRECTORY / "cohort_100_blind_contract_v1.json"
REPORT_PATH = DIRECTORY / "cohort_100_blind_report_v1.json"


def validate(contract: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    gates = contract["sample_gates_for_later_protocol"]
    geometry = contract["geometry"]
    pins = contract["overlap_source_pins"]
    report_state_valid = True
    if REPORT_PATH.exists():
        report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
        report_state_valid = (
            report.get("input_hashes", {}).get("contract") == sha256(CONTRACT_PATH)
            and report.get("outcomes_accessed") is False
        )
    return {
        "source_manifest_hash_matches": sha256(root / contract["source_manifest"]["path"]) == contract["source_manifest"]["sha256"],
        "causal_semantics_hash_matches": sha256(root / contract["causal_semantics"]["path"]) == contract["causal_semantics"]["sha256"],
        "overlap_source_hashes_match": all(sha256(root / pin["path"]) == pin["sha256"] for pin in pins.values()),
        "partition_is_frozen_80_20": contract["partition_rule"]["development_count"] == 80 and contract["partition_rule"]["held_out_count"] == 20 and contract["partition_rule"]["uses_price_results"] is False and contract["partition_rule"]["uses_candidate_counts"] is False,
        "payoff_gate_is_frozen": geometry["adverse_slippage_fraction"] == "0.0002" and geometry["minimum_live_rr"] == "1.5",
        "sample_gates_match_charter": gates["development_post_slippage_rr_eligible_plans_gte"] == 30 and gates["held_out_post_slippage_rr_eligible_plans_gte"] == 20 and gates["development_symbol_count_gte"] == 4 and gates["held_out_symbol_count_gte"] == 2,
        "prefix_audit_is_outcome_blind": contract["prefix_audit"]["outcomes_used"] is False and len(contract["prefix_audit"]["symbols"]) == 3 and len(contract["prefix_audit"]["cutoff_fractions"]) == 2,
        "overlap_is_tag_only": contract["overlap_measurement"]["policy"].startswith("TAG_AND_COUNT_ONLY"),
        "outcomes_closed": contract["outcomes_accessed"] is False,
        "runtime_authority_closed": contract["runtime_change_authorized"] is False and contract["live_order_authorized"] is False,
        "write_once_report_absent_or_hash_bound": report_state_valid,
    }


def main() -> int:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    checks = validate(contract)
    if not all(checks.values()):
        raise ValueError(f"EXP-0044 blind protocol invalid: {checks}")
    print(json.dumps({"status": "VALID_FROZEN_BLIND_PROTOCOL", "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
