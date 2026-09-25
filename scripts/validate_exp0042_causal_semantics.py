"""Validate the frozen EXP-0042 causal-semantics contract."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0042-d1-fvg-rebalance-charter"
SEMANTICS_PATH = DIRECTORY / "causal_semantics_v1.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate(contract: dict[str, Any], root: Path = ROOT) -> dict[str, bool]:
    source = contract["source_contract"]
    touch = contract["freshness_and_touch"]
    confirmation = contract["four_hour_redisplacement"]
    entry = contract["entry"]
    assurance = contract["causality_assurance"]
    authority = contract["claim_boundaries"]
    return {
        "source_contract_hash_matches": sha256(root / source["path"]) == source["sha256"],
        "utc_closed_bar_clock": contract["clock_and_bar_contract"]["timezone"] == "UTC" and contract["clock_and_bar_contract"]["closed_bars_only"],
        "whole_post_creation_touch": contract["clock_and_bar_contract"]["touch_bar_must_be_wholly_post_creation"],
        "one_owner_before_gap": contract["daily_structure_leg_ownership"]["direction_source"].startswith("UNIQUE_LATEST_CONFIRMED"),
        "first_partial_only": touch["eligible_candidate_start"] == "FIRST_PARTIAL_TOUCH_ONLY" and touch["full_first_touch"].startswith("INVALIDATED"),
        "prebar_swing_only": confirmation["swing_availability_ceiling"] == "CONFIRMATION_BAR_EVENT_TIME",
        "fixed_confirmation_window": confirmation["window"].endswith("INCLUSIVE") and confirmation["inherited_control_not_tuned"],
        "next_contiguous_open": entry["event_time"].startswith("EXACTLY_") and entry["price"] == "OPEN",
        "overlap_tag_only": contract["deduplication_and_overlap"]["overlap_action"].startswith("TAG_AND_COUNT"),
        "prefix_test_required": "FUTURE_SUFFIX_PREFIX_INVARIANCE" in assurance["required_tests"],
        "no_outcomes": assurance["outcomes_permitted"] is False,
        "all_authority_closed": not any(authority.values()),
    }


def main() -> int:
    contract = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    checks = validate(contract)
    if not all(checks.values()):
        raise ValueError(f"EXP-0042 causal semantics invalid: {checks}")
    print(json.dumps({"status": "VALID_FROZEN_CAUSAL_SEMANTICS", "checks": checks}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
