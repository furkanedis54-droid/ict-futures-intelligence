"""Validate and expose pure EXP-0038 entry-semantics measurements."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any


DEFAULT_PATH = Path(
    "experiments/EXP-0038-trader-intraday-playbook-specification/entry_semantics_v1.json"
)


def is_wick_rejection(
    *,
    open_price: Decimal,
    high: Decimal,
    low: Decimal,
    close: Decimal,
    direction: str,
    minimum_ratio: Decimal = Decimal("1.0"),
) -> bool:
    if not (low <= min(open_price, close) <= max(open_price, close) <= high):
        raise ValueError("OHLC prices are inconsistent")
    if direction not in {"BULLISH", "BEARISH"}:
        raise ValueError("direction must be BULLISH or BEARISH")
    if minimum_ratio <= 0:
        raise ValueError("minimum_ratio must be positive")
    body = abs(close - open_price)
    if body == 0:
        return False
    midpoint = (high + low) / Decimal("2")
    if direction == "BULLISH":
        wick = min(open_price, close) - low
        closes_in_directional_half = close >= midpoint
    else:
        wick = high - max(open_price, close)
        closes_in_directional_half = close <= midpoint
    return wick / body >= minimum_ratio and closes_in_directional_half


def evaluate(contract: dict[str, Any]) -> dict[str, Any]:
    principles = contract.get("principles", {})
    structure = contract.get("structure", {})
    wick = contract.get("wick_rejection", {})
    families = contract.get("location_families", [])
    gates = contract.get("gates", {})
    reason_codes = contract.get("reason_codes", [])
    family_ids = [item.get("family_id") for item in families]

    checks = {
        "identity_matches_exp0038": contract.get("experiment_id") == "EXP-0038",
        "authority_is_blind_annotation_only": contract.get("authority") == "OFFLINE_BLIND_ANNOTATION_ONLY",
        "outcome_blind": principles.get("outcome_blind") is True,
        "generic_reaction_excluded": principles.get("generic_discretionary_reaction_route_allowed") is False,
        "no_correlated_vote_stacking": principles.get("correlated_location_families_create_extra_votes") is False,
        "controlled_union_disabled": principles.get("controlled_union_enabled") is False,
        "location_families_unique": len(family_ids) == 2 and len(set(family_ids)) == 2,
        "existing_causal_location_engines_used": {item.get("implementation") for item in families} == {
            "engine.imbalance.FVGDetector",
            "engine.imbalance.OrderBlockDetector",
        },
        "causal_two_sided_swings": structure.get("left_bars") == 2 and structure.get("right_bars") == 2 and structure.get("strict_extrema") is True,
        "choch_is_mss_not_bos": structure.get("choch_mapping") == "StructureBreakType.MSS" and structure.get("bos_is_entry_choch") is False,
        "wick_threshold_frozen": Decimal(wick.get("minimum_wick_to_body_ratio", "0")) == Decimal("1.0") and wick.get("zero_body_allowed") is False,
        "reason_codes_unique": bool(reason_codes) and len(reason_codes) == len(set(reason_codes)),
        "gates_fail_closed": gates.get("blind_entry_fact_annotation_authorized") is True
        and all(gates.get(name) is False for name in (
            "trade_plan_generation_authorized",
            "outcome_replay_authorized",
            "risk_ablation_authorized",
            "forward_shadow_authorized",
            "production_authorized",
        )),
    }
    passed = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "ENTRY_SEMANTICS_V1_REGISTERED" if passed else "ENTRY_SEMANTICS_INVALID",
        "checks": checks,
        "location_family_count": len(families),
        "reason_code_count": len(reason_codes),
        "blind_entry_fact_annotation_authorized": passed,
        "outcome_replay_authorized": False,
        "production_authorized": False,
    }


def main() -> None:
    contract = json.loads(DEFAULT_PATH.read_text(encoding="utf-8"))
    print(json.dumps(evaluate(contract), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
