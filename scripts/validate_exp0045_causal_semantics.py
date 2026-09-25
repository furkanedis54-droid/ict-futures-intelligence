"""Validate the frozen EXP-0045 causal-semantics contract."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0045-d1-dealing-range-value-repricing-charter"
SEMANTICS_PATH = DIRECTORY / "causal_semantics_v1.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(contract: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    clock = contract["clock_and_availability"]
    range_ = contract["daily_dealing_range"]
    impulse = contract["internal_four_hour_displacement"]
    fvg = contract["owned_four_hour_fvg"]
    entry = contract["first_repricing_and_h1_confirmation"]
    invalidation = contract["pre_entry_invalidation"]
    payoff = contract["invalidation_and_destination"]
    assurance = contract["causality_assurance"]
    return {
        "source_hash_matches": sha256(root / contract["source_contract"]["path"]) == contract["source_contract"]["sha256"],
        "utc_closed_bar_clock": clock["timezone"] == "UTC" and clock["closed_bars_only"],
        "right_window_daily_swings": clock["daily_swing_available_at"] == "RIGHT_WINDOW_CONFIRMATION_TIMESTAMP",
        "third_bar_fvg_availability": clock["four_hour_fvg_available_at"].startswith("THIRD_SOURCE_4H_CANDLE"),
        "directional_range_pairing": range_["bullish_pair"].startswith("LATEST_UNIQUE") and range_["bearish_pair"].startswith("LATEST_UNIQUE"),
        "ambiguous_pair_rejected": range_["tie_rule"].startswith("DISTINCT_PRICES"),
        "frozen_midpoint": range_["equilibrium"].startswith("ARITHMETIC_MIDPOINT") and range_["later_swings"].startswith("DO_NOT_REWRITE"),
        "pre_impulse_anchor": impulse["anchor"].endswith("STRICTLY_EARLIER_IN_EVENT_TIME"),
        "strict_inside_range": impulse["inside_range_rule"].startswith("IMPULSE_CLOSE_STRICTLY_BETWEEN"),
        "exact_fvg_ownership": fvg["ownership"].startswith("FVG_CREATED_EXACTLY_FOUR_HOURS"),
        "whole_fvg_inside_value_half": "LOW_LE_BOTTOM" in fvg["bullish_value_half"] and "TOP_LE_EQUILIBRIUM" in fvg["bullish_value_half"] and "EQUILIBRIUM_LE_BOTTOM" in fvg["bearish_value_half"] and "TOP_LE_HIGH" in fvg["bearish_value_half"],
        "first_partial_only": entry["entry_reference"].startswith("FIRST_PARTIAL_TOUCH") and entry["later_rejection_or_second_repricing"].startswith("STALE"),
        "fixed_contiguous_h1_window": entry["entry_window"].endswith("INCLUSIVE") and entry["window_reused_not_tuned"] and entry["contiguous_h1_required"],
        "full_mitigation_precedes_rejection": entry["full_mitigation_precedence"].startswith("INVALIDATED_BEFORE"),
        "range_acceptance_invalidates": invalidation["external_range_acceptance"].startswith("ANY_AVAILABLE_4H_CLOSE"),
        "local_structural_stop": payoff["bullish_stop_reference"].startswith("EXACT_OWNED_4H_FVG_BOTTOM") and payoff["bearish_stop_reference"].startswith("EXACT_OWNED_4H_FVG_TOP"),
        "causal_same_direction_target": payoff["destination"].startswith("NEAREST_SAME_DIRECTION_DAILY_SWING"),
        "post_slippage_rr": payoff["post_slippage_entry"].startswith("DIRECTIONALLY_ADVERSE") and payoff["minimum_live_rr"] == "1.5",
        "one_candidate_per_key": contract["deduplication_and_overlap"]["maximum_primary_candidate_per_key"] == 1,
        "prefix_and_symmetry_tests_required": {"LONG_SHORT_SYMMETRY", "FUTURE_SUFFIX_PREFIX_INVARIANCE"}.issubset(assurance["required_tests"]),
        "no_outcomes": assurance["outcomes_permitted"] is False,
        "all_authority_closed": not any(contract["claim_boundaries"].values()),
    }


def main() -> int:
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    checks = validate(contract)
    if not all(checks.values()):
        raise RuntimeError(f"EXP-0045 causal semantics invalid: {checks}")
    print(json.dumps({"status": "VALID_FROZEN_CAUSAL_SEMANTICS", "next_gate": "EXP0045_OUTCOME_BLIND_100_SYMBOL_PROTOCOL", "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
