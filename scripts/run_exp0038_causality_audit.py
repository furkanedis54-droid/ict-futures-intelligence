"""Audit EXP-0038 derived trade-plan facts for future-suffix invariance."""

from __future__ import annotations

from collections import Counter
from datetime import timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from typing import Any

try:
    from scripts.run_exp0038_blind_annotation import load_bars
    from scripts.run_exp0038_entry_funnel import DEFINITIONS_PATH, prepare_funnel_inputs
    from scripts.run_exp0038_trade_plan_feasibility import (
        COHORT_MANIFEST_PATH,
        ROOT,
        _invalidated_before_entry,
        daily_structure,
        daily_trend_at,
        entry_facts_for_opportunity,
        opportunity_contexts,
    )
    from scripts.validate_exp0038_trade_plan_semantics import (
        lifecycle_state,
        room_label,
        structural_invalidation,
        target_price,
    )
except ModuleNotFoundError:  # Direct ``python scripts/...`` execution.
    from run_exp0038_blind_annotation import load_bars
    from run_exp0038_entry_funnel import DEFINITIONS_PATH, prepare_funnel_inputs
    from run_exp0038_trade_plan_feasibility import (
        COHORT_MANIFEST_PATH,
        ROOT,
        _invalidated_before_entry,
        daily_structure,
        daily_trend_at,
        entry_facts_for_opportunity,
        opportunity_contexts,
    )
    from validate_exp0038_trade_plan_semantics import (
        lifecycle_state,
        room_label,
        structural_invalidation,
        target_price,
    )


EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
CONTRACT_PATH = EXPERIMENT / "causality_audit_v1.json"
REPORT_PATH = EXPERIMENT / "causality_audit_report.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def derived_signatures(
    bars: tuple[Any, ...], definitions: dict[str, Any], *, symbol: str
) -> dict[str, dict[str, Any]]:
    prepared = prepare_funnel_inputs(bars, symbol=symbol)
    contexts, _ = opportunity_contexts(bars, definitions)
    swings, _ = daily_structure(bars, symbol=symbol)
    minute_by_event = {bar.event_time: bar for bar in bars}
    available_times = [bar.available_at for bar in bars]
    assessed_at = max(available_times)
    signatures: dict[str, dict[str, Any]] = {}
    for context in contexts:
        opportunity = context.opportunity
        trend, trend_confirmed_at = daily_trend_at(swings, opportunity.raid_available_at)
        aligned = trend == opportunity.direction
        plans: list[dict[str, Any]] = []
        facts = entry_facts_for_opportunity(opportunity, prepared) if aligned else []
        for fact in facts:
            plan: dict[str, Any] = {
                "route": fact.route,
                "location_family": fact.location_family,
                "location_timeframe": fact.location_timeframe,
                "location_created_at": fact.location.created_at.isoformat(),
                "location_source_event_time": fact.location.source_event_time.isoformat(),
                "location_impulse_event_time": fact.location.impulse_event_time.isoformat(),
                "location_first_touch_at": (
                    fact.location.first_touch_at.isoformat()
                    if fact.location.first_touch_at is not None
                    else None
                ),
                "location_lower": str(fact.location.lower),
                "location_upper": str(fact.location.upper),
                "confirmation_at": fact.confirmation_at.isoformat(),
            }
            if fact.confirmation_at >= opportunity.window_end:
                plan["lifecycle"] = "EXPIRED"
                plans.append(plan)
                continue
            reference = minute_by_event.get(fact.confirmation_at)
            if reference is None:
                plan["lifecycle"] = "DATA_UNAVAILABLE"
                plans.append(plan)
                continue
            invalidation = structural_invalidation(
                opportunity.direction,
                context.raid_extreme,
                fact.location.lower,
                fact.location.upper,
            )
            entry = reference.open
            plan.update({
                "reference_entry_at": reference.event_time.isoformat(),
                "reference_entry": str(entry),
                "invalidation": str(invalidation),
            })
            structurally_valid = (
                opportunity.direction == "BULLISH" and entry > invalidation
            ) or (
                opportunity.direction == "BEARISH" and entry < invalidation
            )
            if not structurally_valid:
                plan["lifecycle"] = "NO_TRADE"
                plans.append(plan)
                continue
            invalidated = _invalidated_before_entry(
                direction=opportunity.direction,
                invalidation=invalidation,
                raid_available_at=opportunity.raid_available_at,
                entry_at=fact.confirmation_at,
                bars=bars,
                available_times=available_times,
            )
            if invalidated:
                plan["lifecycle"] = "INVALIDATED"
                plans.append(plan)
                continue
            plan.update({
                "target_2r": str(target_price(opportunity.direction, entry, invalidation, Decimal("2"))),
                "target_3r": str(target_price(opportunity.direction, entry, invalidation, Decimal("3"))),
                "room_label": room_label(
                    opportunity.direction,
                    entry,
                    invalidation,
                    context.opposite_asia_boundary,
                ),
                "lifecycle": lifecycle_state(
                    reference_entry_at=fact.confirmation_at,
                    assessed_at=assessed_at,
                    window_end=opportunity.window_end,
                    invalidated_before_entry=False,
                    data_available=True,
                ),
            })
            plans.append(plan)
        key = f"{opportunity.local_date.isoformat()}:{opportunity.raid_side}"
        signatures[key] = {
            "local_date": opportunity.local_date.isoformat(),
            "raid_side": opportunity.raid_side,
            "direction": opportunity.direction,
            "raid_available_at": opportunity.raid_available_at.isoformat(),
            "raid_extreme": str(context.raid_extreme),
            "asia_high": str(context.asia_high),
            "asia_low": str(context.asia_low),
            "opposite_asia_boundary": str(context.opposite_asia_boundary),
            "window_end": opportunity.window_end.isoformat(),
            "daily_trend": trend,
            "daily_trend_latest_confirmation": (
                trend_confirmed_at.isoformat() if trend_confirmed_at is not None else None
            ),
            "daily_aligned": aligned,
            "plans": plans,
        }
    return signatures


def _coverage(signatures: dict[str, dict[str, Any]]) -> dict[str, Any]:
    trends = Counter()
    routes = Counter()
    lifecycle = Counter()
    rooms = Counter()
    for signature in signatures.values():
        trends[signature["daily_trend"]] += 1
        for plan in signature["plans"]:
            routes[plan["route"]] += 1
            lifecycle[plan["lifecycle"]] += 1
            if plan.get("room_label") is not None:
                rooms[plan["room_label"]] += 1
    return {
        "daily_states": dict(sorted(trends.items())),
        "routes": dict(sorted(routes.items())),
        "lifecycle_states": dict(sorted(lifecycle.items())),
        "room_labels": dict(sorted(rooms.items())),
    }


def build_report() -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    definitions = json.loads(DEFINITIONS_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(COHORT_MANIFEST_PATH.read_text(encoding="utf-8"))
    symbol = contract["dataset_symbol"]
    dataset = manifest["datasets"][symbol]
    path = ROOT / dataset["path"]
    if _sha256(path) != dataset["sha256"]:
        raise RuntimeError("dataset hash mismatch")
    bars = load_bars(path)
    full = derived_signatures(bars, definitions, symbol=symbol)
    comparisons = []
    for days in contract["prefix_cutoff_days"]:
        cutoff = bars[0].available_at + timedelta(days=int(days))
        prefix = tuple(bar for bar in bars if bar.available_at <= cutoff)
        prefix_signatures = derived_signatures(prefix, definitions, symbol=symbol)
        eligible_full = {
            key: value
            for key, value in full.items()
            if value["window_end"] <= cutoff.isoformat()
        }
        keys = sorted(set(prefix_signatures) | set(eligible_full))
        mismatches = [
            key for key in keys if prefix_signatures.get(key) != eligible_full.get(key)
        ]
        comparisons.append({
            "cutoff_days": days,
            "cutoff": cutoff.isoformat(),
            "prefix_rows": len(prefix),
            "prefix_opportunities": len(prefix_signatures),
            "full_eligible_opportunities": len(eligible_full),
            "prefix_signature_sha256": _canonical_hash(prefix_signatures),
            "full_eligible_signature_sha256": _canonical_hash(eligible_full),
            "mismatch_count": len(mismatches),
            "mismatch_keys": mismatches[:20],
            "exact_match": not mismatches and len(prefix_signatures) == len(eligible_full),
        })
    coverage = _coverage(full)
    routes = set(coverage["routes"])
    required_routes = {
        "WICK_REJECTION_5M", "WICK_REJECTION_15M", "CHOCH_5M", "CHOCH_1M_LEGACY"
    }
    passed = (
        all(item["exact_match"] for item in comparisons)
        and routes == required_routes
        and set(coverage["daily_states"]) == {"BULLISH", "BEARISH", "UNRESOLVED"}
    )
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "risk_package": "RA-01",
        "status": "END_TO_END_CAUSALITY_PROVEN" if passed else "CAUSALITY_AUDIT_FAILED",
        "authority": "OFFLINE_CAUSALITY_AUDIT_ONLY",
        "input_hashes": {
            "contract_sha256": _sha256(CONTRACT_PATH),
            "dataset_sha256": dataset["sha256"],
            "definitions_sha256": _sha256(DEFINITIONS_PATH),
        },
        "dataset_symbol": symbol,
        "dataset_rows": len(bars),
        "opportunities_audited": len(full),
        "comparisons": comparisons,
        "coverage": coverage,
        "required_chain": contract["required_chain"],
        "future_suffix_mismatch_count": sum(item["mismatch_count"] for item in comparisons),
        "outcomes_computed": False,
        "execution_simulated": False,
        "route_or_target_selected": False,
        "strategy_decisions_changed": False,
        "production_authorized": False,
    }


def main() -> None:
    payload = build_report()
    REPORT_PATH.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
