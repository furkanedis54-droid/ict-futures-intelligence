"""Validate the frozen EXP-0044 causal-semantics contract."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0044-d1-external-liquidity-reversal-charter"
SEMANTICS_PATH = DIRECTORY / "causal_semantics_v1.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(contract: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    clock = contract["clock_and_availability"]
    raid = contract["first_raid_and_reclaim"]
    reversal = contract["four_hour_reversal"]
    entry = contract["h1_location_and_confirmation"]
    payoff = contract["invalidation_and_destination"]
    assurance = contract["causality_assurance"]
    return {
        "source_hash_matches": sha256(root / contract["source_contract"]["path"]) == contract["source_contract"]["sha256"],
        "utc_closed_bar_clock": clock["timezone"] == "UTC" and clock["closed_bars_only"],
        "right_window_daily_swing": clock["daily_swing_available_at"] == "RIGHT_WINDOW_CONFIRMATION_TIMESTAMP",
        "unique_daily_direction": contract["daily_context"]["direction"].startswith("UNIQUE_LATEST_CONFIRMED"),
        "strict_first_raid_reclaim": raid["first_trade_through_only"] is True and "STRICTLY" in raid["bullish_daily_raid"] and "STRICTLY" in raid["reclaim"],
        "acceptance_terminal": raid["first_trade_through_acceptance"].startswith("TERMINAL"),
        "pre_raid_anchor": reversal["anchor"].endswith("BY_RAID_BAR_EVENT_TIME"),
        "fixed_reversal_window": reversal["window"].endswith("INCLUSIVE") and reversal["window_inherited_not_tuned"],
        "owned_h1_window": entry["owned_fvg_creation_window"].startswith("STRICTLY_AFTER"),
        "partial_only": entry["partial_first_touch"].startswith("ELIGIBLE") and entry["full_mitigation_before_rejection"].startswith("INVALIDATED"),
        "contiguous_h1_required": entry["missing_contiguous_h1_bar"] == "DATA_UNAVAILABLE",
        "structural_stop": payoff["stop_reference"].startswith("EXACT_FIRST_RAID_CANDLE_EXTREME"),
        "causal_target": payoff["destination"].startswith("NEAREST_OPPOSING_DAILY_SWING"),
        "post_slippage_rr": payoff["post_slippage_entry"].startswith("DIRECTIONALLY_ADVERSE") and payoff["minimum_live_rr"] == "1.5",
        "one_candidate_per_level": contract["deduplication_and_overlap"]["maximum_primary_candidate_per_daily_level_lifecycle"] == 1,
        "prefix_test_required": "FUTURE_SUFFIX_PREFIX_INVARIANCE" in assurance["required_tests"],
        "no_outcomes": assurance["outcomes_permitted"] is False,
        "all_authority_closed": not any(contract["claim_boundaries"].values()),
    }


def main() -> int:
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    checks = validate(contract)
    if not all(checks.values()):
        raise RuntimeError(f"EXP-0044 causal semantics invalid: {checks}")
    print(json.dumps({"status": "VALID_FROZEN_CAUSAL_SEMANTICS", "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
