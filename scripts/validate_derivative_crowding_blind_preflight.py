"""Validate the frozen, readiness-locked derivative-crowding preflight."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = ROOT / "docs/DERIVATIVE_CROWDING_BLIND_PREFLIGHT_V1.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate(contract: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    population = contract["population"]
    readiness = contract["readiness_lock"]
    record = contract["record_contract"]
    gates = contract["sample_gates_for_later_outcome_protocol"]
    payoff = contract["payoff_gates"]
    return {
        "source_hashes_match": all(
            _sha256(root / pin["path"]) == pin["sha256"]
            for pin in contract["source_pins"].values()
        ),
        "candidate_has_no_experiment_id": contract["experiment_id_assigned"] is False,
        "frozen_100_symbol_80_20_partition": population["registered_symbols"] == 100 and population["development_count"] == 80 and population["held_out_count"] == 20 and population["uses_candidate_counts_or_outcomes"] is False,
        "warmup_readiness_locked": readiness["real_annotation_authorized_now"] is False and readiness["all_eligible_symbols_require_contiguous_oi_panels"] == 8653 and readiness["all_eligible_symbols_require_raw_funding_settlements"] == 91 and readiness["minimum_contiguous_live_hours"] == 24 and readiness["unresolved_gaps_must_equal"] == 0,
        "terminal_one_episode_one_plan": record["terminal_records_only"] is True and record["exact_redelivery"] == "COLLAPSE" and record["conflicting_same_key"] == "FAIL_CLOSED" and record["maximum_reference_plans_per_episode"] == 1,
        "full_reason_funnel_frozen": len(contract["funnel"]["terminal_statuses"]) == 13 and len(contract["funnel"]["stages"]) == 10 and contract["funnel"]["reached_stages_must_be_exact_ordered_prefix"] is True,
        "supply_gates_frozen": gates == {"development_eligible_plans_gte": 30, "development_symbol_count_gte": 4, "development_max_single_symbol_share_lte": 0.40, "held_out_eligible_plans_gte": 20, "held_out_symbol_count_gte": 2, "held_out_max_single_symbol_share_lte": 0.70},
        "payoff_geometry_only": payoff["one_x_minimum_net_rr"] == 1.5 and payoff["net_rr_must_be_monotonic_non_increasing"] is True and payoff["cost_stress_is_geometry_only_not_outcome"] is True,
        "six_prefix_comparisons": len(contract["prefix_audit"]["symbols"]) == 3 and len(contract["prefix_audit"]["cutoff_fractions"]) == 2 and contract["prefix_audit"]["outcomes_used"] is False,
        "real_run_not_executed": contract["synthetic_runner_validation_only"] is True and contract["real_annotation_executed"] is False,
        "all_authority_closed": contract["outcomes_accessed"] is False and contract["runtime_change_authorized"] is False and contract["live_order_authorized"] is False,
    }


def main() -> int:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    checks = validate(contract)
    if not all(checks.values()):
        raise ValueError(f"derivative crowding blind preflight invalid: {checks}")
    print(json.dumps({"status": contract["status"], "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
