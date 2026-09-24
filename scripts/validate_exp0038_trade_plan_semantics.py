"""Validate executable, outcome-blind EXP-0038 trade-plan semantics."""

from __future__ import annotations

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/trade_plan_semantics_v1.json"


def classify_daily_trend(
    swing_highs: list[Decimal], swing_lows: list[Decimal]
) -> str:
    if len(swing_highs) < 2 or len(swing_lows) < 2:
        return "UNRESOLVED"
    highs = swing_highs[-2:]
    lows = swing_lows[-2:]
    if highs[1] > highs[0] and lows[1] > lows[0]:
        return "BULLISH"
    if highs[1] < highs[0] and lows[1] < lows[0]:
        return "BEARISH"
    return "UNRESOLVED"


def structural_invalidation(
    direction: str,
    raid_extreme: Decimal,
    location_lower: Decimal,
    location_upper: Decimal,
) -> Decimal:
    if location_lower > location_upper:
        raise ValueError("location lower boundary must not exceed upper boundary")
    if direction == "BULLISH":
        return min(raid_extreme, location_lower)
    if direction == "BEARISH":
        return max(raid_extreme, location_upper)
    raise ValueError("direction must be BULLISH or BEARISH")


def target_price(
    direction: str, entry: Decimal, invalidation: Decimal, multiple: Decimal
) -> Decimal:
    if multiple <= 0:
        raise ValueError("multiple must be positive")
    if direction == "BULLISH" and entry > invalidation:
        return entry + multiple * (entry - invalidation)
    if direction == "BEARISH" and entry < invalidation:
        return entry - multiple * (invalidation - entry)
    raise ValueError("structural invalidation must be beyond entry")


def room_label(
    direction: str,
    entry: Decimal,
    invalidation: Decimal,
    opposite_asia_boundary: Decimal | None,
) -> str:
    if direction not in {"BULLISH", "BEARISH"}:
        raise ValueError("direction must be BULLISH or BEARISH")
    if opposite_asia_boundary is None:
        return "UNAVAILABLE"
    risk = abs(entry - invalidation)
    if risk <= 0:
        return "UNAVAILABLE"
    reward = (
        opposite_asia_boundary - entry
        if direction == "BULLISH"
        else entry - opposite_asia_boundary
    )
    ratio = reward / risk
    if ratio < Decimal("2"):
        return "LT_2R"
    if ratio < Decimal("3"):
        return "GE_2R_LT_3R"
    return "GE_3R"


def lifecycle_state(
    *,
    reference_entry_at: datetime | None,
    assessed_at: datetime,
    window_end: datetime,
    invalidated_before_entry: bool,
    data_available: bool,
) -> str:
    timestamps = [assessed_at, window_end]
    if reference_entry_at is not None:
        timestamps.append(reference_entry_at)
    if any(value.tzinfo is None or value.utcoffset() is None for value in timestamps):
        raise ValueError("lifecycle timestamps must be timezone-aware")
    if assessed_at > window_end and reference_entry_at is None and data_available:
        return "EXPIRED"
    if not data_available or reference_entry_at is None:
        return "DATA_UNAVAILABLE"
    if invalidated_before_entry:
        return "INVALIDATED"
    if reference_entry_at >= window_end:
        return "EXPIRED"
    if reference_entry_at < assessed_at:
        return "MISSED"
    return "PROPOSED"


def evaluate(contract: dict[str, Any]) -> dict[str, Any]:
    principles = contract.get("principles", {})
    daily = contract.get("daily_trend", {})
    entry = contract.get("reference_entry", {})
    targets = contract.get("targets", {})
    lifecycle = contract.get("lifecycle", {})
    gates = contract.get("gates", {})
    reasons = set(contract.get("reason_codes", []))
    checks = {
        "identity_matches_exp0038": contract.get("experiment_id") == "EXP-0038",
        "authority_is_blind_feasibility_only": contract.get("authority")
        == "OFFLINE_BLIND_TRADE_PLAN_FEASIBILITY_ONLY",
        "outcome_blind_and_reference_not_fill": principles.get("outcome_blind") is True
        and principles.get("reference_entry_is_not_a_fill_claim") is True,
        "daily_identity_is_causal_and_fail_closed": daily.get("timeframe") == "1d"
        and daily.get("calendar") == "UTC"
        and daily.get("otherwise") == "UNRESOLVED"
        and principles.get("unresolved_daily_trend_means_no_trade_plan") is True,
        "all_entry_routes_are_registered": set(entry.get("routes", [])) == {
            "WICK_REJECTION_5M", "WICK_REJECTION_15M", "CHOCH_5M", "CHOCH_1M_LEGACY"
        },
        "reference_entry_uses_next_contiguous_minute": entry.get("order_semantics")
        == "REFERENCE_MARKET_ENTRY"
        and "confirmation available_at" in entry.get("price", ""),
        "structural_stop_owns_invalidation": principles.get("structural_invalidation_owns_stop") is True
        and principles.get("volatility_cannot_replace_stop") is True,
        "two_unselected_target_arms": targets.get("mechanical_arms_r") == ["2", "3"]
        and targets.get("hard_room_gate_authorized") is False
        and targets.get("target_arm_selection_authorized") is False,
        "lifecycle_is_terminal_and_prioritized": lifecycle.get("priority")
        == ["DATA_UNAVAILABLE", "INVALIDATED", "EXPIRED", "MISSED", "PROPOSED"]
        and "do_not_chase=true" in lifecycle.get("MISSED", ""),
        "required_reason_codes_present": {
            "DAILY_TREND_UNRESOLVED", "DAILY_TREND_MISALIGNED",
            "REFERENCE_ENTRY_MINUTE_UNAVAILABLE", "REFERENCE_ENTRY_AFTER_WINDOW",
            "STRUCTURAL_INVALIDATION_WRONG_SIDE", "INVALIDATED_BEFORE_ENTRY",
            "DO_NOT_CHASE_MISSED", "HISTORICAL_EXECUTION_COSTS_UNAVAILABLE",
        }.issubset(reasons),
        "outcomes_runtime_and_sizing_are_closed": gates.get("trade_fill_simulation_authorized") is False
        and gates.get("outcome_replay_authorized") is False
        and gates.get("route_or_target_selection_authorized") is False
        and gates.get("risk_ablation_authorized") is False
        and gates.get("forward_shadow_authorized") is False
        and gates.get("production_authorized") is False
        and contract.get("risk_context", {}).get("sizing_authorized") is False,
    }
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "TRADE_PLAN_SEMANTICS_V1_VALID" if passed else "TRADE_PLAN_SEMANTICS_INVALID",
        "checks": checks,
        "blind_feasibility_annotation_authorized": passed,
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    print(json.dumps(evaluate(json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
