"""Run EXP-0038 ten-symbol outcome-blind trade-plan feasibility annotation.

The report describes causal plan availability only.  It never reads future
trade outcomes, simulates fills, selects a route/target, or changes runtime
strategy behavior.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
import gc
import hashlib
import json
import os
from pathlib import Path
from statistics import median
import sys
from typing import Any, Iterable

from core.domain import StructureBreakType, SwingType
from data.aggregation import TimeframeAggregator
from engine.structure import SwingDetector

try:
    from scripts.run_exp0038_blind_annotation import (
        MinuteBar,
        _local_dates,
        _observation_end,
        build_session_range,
        first_raids,
        load_bars,
    )
    from scripts.run_exp0038_entry_funnel import (
        DEFINITIONS_PATH,
        Opportunity,
        ResearchLocation,
        _touches_for_opportunity,
        prepare_funnel_inputs,
        to_candles,
    )
    from scripts.validate_exp0038_entry_semantics import is_wick_rejection
    from scripts.validate_exp0038_trade_plan_semantics import (
        classify_daily_trend,
        lifecycle_state,
        room_label,
        structural_invalidation,
        target_price,
    )
except ModuleNotFoundError:  # Direct ``python scripts/...`` execution.
    from run_exp0038_blind_annotation import (
        MinuteBar,
        _local_dates,
        _observation_end,
        build_session_range,
        first_raids,
        load_bars,
    )
    from run_exp0038_entry_funnel import (
        DEFINITIONS_PATH,
        Opportunity,
        ResearchLocation,
        _touches_for_opportunity,
        prepare_funnel_inputs,
        to_candles,
    )
    from validate_exp0038_entry_semantics import is_wick_rejection
    from validate_exp0038_trade_plan_semantics import (
        classify_daily_trend,
        lifecycle_state,
        room_label,
        structural_invalidation,
        target_price,
    )


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
COHORT_PATH = EXPERIMENT / "minute_cohort_v1.json"
COHORT_MANIFEST_PATH = EXPERIMENT / "minute_cohort_manifest_v1.json"
TRADE_PLAN_PATH = EXPERIMENT / "trade_plan_semantics_v1.json"
DEFAULT_REPORT_PATH = EXPERIMENT / "trade_plan_feasibility_report.json"
DEFAULT_CHECKPOINT_DIR = ROOT / "artifacts/exp0038-trade-plan-feasibility"


@dataclass(frozen=True, slots=True)
class OpportunityContext:
    opportunity: Opportunity
    raid_extreme: Decimal
    asia_high: Decimal
    asia_low: Decimal
    opposite_asia_boundary: Decimal


@dataclass(frozen=True, slots=True)
class EntryFact:
    route: str
    location_family: str
    location_timeframe: str
    confirmation_at: datetime
    location: ResearchLocation


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _analysis_key(symbol: str, dataset_sha256: str) -> str:
    digest = hashlib.sha256()
    digest.update(symbol.encode("utf-8"))
    digest.update(dataset_sha256.encode("ascii"))
    for path in (
        DEFINITIONS_PATH,
        COHORT_PATH,
        TRADE_PLAN_PATH,
        Path(__file__),
        ROOT / "scripts/run_exp0038_blind_annotation.py",
        ROOT / "scripts/run_exp0038_entry_funnel.py",
        ROOT / "scripts/validate_exp0038_trade_plan_semantics.py",
    ):
        digest.update(_sha256(path).encode("ascii"))
    return digest.hexdigest()


def _load_checkpoint(path: Path, analysis_key: str) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if payload.get("analysis_key") != analysis_key:
        return None
    result = payload.get("result")
    return result if isinstance(result, dict) else None


def _write_checkpoint(path: Path, analysis_key: str, result: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps({"analysis_key": analysis_key, "result": result}, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def opportunity_contexts(
    bars: tuple[MinuteBar, ...], definitions: dict[str, Any]
) -> tuple[list[OpportunityContext], dict[str, int]]:
    asia = next(
        item
        for item in definitions["session_interpretations"]
        if item.get("selected_for_blind_annotation") is True
    )
    evaluated_at = max(bar.available_at for bar in bars)
    bar_index = {bar.event_time: bar for bar in bars}
    contexts: list[OpportunityContext] = []
    excluded = Counter({
        "DUAL_RAID_AMBIGUOUS": 0,
        "NO_RAID": 0,
        "INCOMPLETE_SESSION": 0,
    })
    for local_date in _local_dates(bars, asia["timezone"]):
        session_range = build_session_range(
            bars,
            local_date,
            asia,
            evaluated_at=evaluated_at,
            bar_index=bar_index,
        )
        if session_range is None:
            excluded["INCOMPLETE_SESSION"] += 1
            continue
        raids = first_raids(
            bars,
            session_range,
            observation_end_utc=_observation_end(local_date, asia),
            evaluated_at=evaluated_at,
            bar_index=bar_index,
        )
        if len(raids) == 2:
            excluded["DUAL_RAID_AMBIGUOUS"] += 1
            continue
        if not raids:
            excluded["NO_RAID"] += 1
            continue
        raid = raids[0]
        direction = "BULLISH" if raid.side == "LOW" else "BEARISH"
        contexts.append(OpportunityContext(
            opportunity=Opportunity(
                local_date=local_date,
                raid_side=raid.side,
                direction=direction,
                raid_available_at=raid.available_at,
                window_end=_observation_end(local_date, asia),
            ),
            raid_extreme=raid.extreme_price,
            asia_high=session_range.wick_high,
            asia_low=session_range.wick_low,
            opposite_asia_boundary=(
                session_range.wick_high
                if direction == "BULLISH"
                else session_range.wick_low
            ),
        ))
    return contexts, dict(sorted(excluded.items()))


def daily_structure(bars: tuple[MinuteBar, ...], *, symbol: str) -> tuple[list[Any], int]:
    daily = TimeframeAggregator().aggregate_candles(
        to_candles(bars, symbol=symbol), "1d"
    )
    return SwingDetector(2, 2).detect_swings(daily), len(daily)


def daily_trend_at(swings: Iterable[Any], decision_at: datetime) -> tuple[str, datetime | None]:
    eligible = [swing for swing in swings if swing.confirmed_at <= decision_at]
    highs = [Decimal(str(swing.price)) for swing in eligible if swing.swing_type is SwingType.SWING_HIGH]
    lows = [Decimal(str(swing.price)) for swing in eligible if swing.swing_type is SwingType.SWING_LOW]
    latest_confirmation = max(
        (swing.confirmed_at for swing in eligible), default=None
    )
    return classify_daily_trend(highs, lows), latest_confirmation


def _first_by_key(facts: Iterable[EntryFact]) -> list[EntryFact]:
    chosen: dict[tuple[str, str, str], EntryFact] = {}
    for fact in facts:
        key = (fact.route, fact.location_family, fact.location_timeframe)
        current = chosen.get(key)
        ordering = (fact.confirmation_at, fact.location.created_at, fact.location.lower, fact.location.upper)
        if current is None or ordering < (
            current.confirmation_at,
            current.location.created_at,
            current.location.lower,
            current.location.upper,
        ):
            chosen[key] = fact
    return sorted(
        chosen.values(),
        key=lambda item: (
            item.confirmation_at,
            item.route,
            item.location_family,
            item.location_timeframe,
        ),
    )


def entry_facts_for_opportunity(
    opportunity: Opportunity,
    prepared: dict[str, Any],
) -> list[EntryFact]:
    candles_by_timeframe = prepared["candles_by_timeframe"]
    locations_by_timeframe = prepared["locations_by_timeframe"]
    breaks_by_timeframe = prepared["breaks_by_timeframe"]
    touches: dict[str, list[tuple[ResearchLocation, Any]]] = {
        timeframe: _touches_for_opportunity(
            opportunity,
            candles_by_timeframe[timeframe],
            locations_by_timeframe[timeframe],
        )
        for timeframe in ("5m", "15m")
    }
    facts: list[EntryFact] = []
    for timeframe in ("5m", "15m"):
        for location, candle in touches[timeframe]:
            if is_wick_rejection(
                open_price=Decimal(str(candle.open)),
                high=Decimal(str(candle.high)),
                low=Decimal(str(candle.low)),
                close=Decimal(str(candle.close)),
                direction=opportunity.direction,
            ):
                facts.append(EntryFact(
                    route=f"WICK_REJECTION_{timeframe.upper()}",
                    location_family=location.family,
                    location_timeframe=timeframe,
                    confirmation_at=candle.available_at,
                    location=location,
                ))

    route_specs = (
        ("CHOCH_5M", "5m", ("5m",)),
        ("CHOCH_1M_LEGACY", "1m", ("5m", "15m")),
    )
    for route, break_timeframe, location_timeframes in route_specs:
        eligible_breaks = [
            event
            for event in breaks_by_timeframe[break_timeframe]
            if event.break_type is StructureBreakType.MSS
            and event.direction.value == opportunity.direction
            and opportunity.raid_available_at <= event.confirmed_at <= opportunity.window_end
        ]
        for location_timeframe in location_timeframes:
            for location, touch in touches[location_timeframe]:
                event = next(
                    (
                        candidate
                        for candidate in eligible_breaks
                        if candidate.confirmed_at >= touch.available_at
                    ),
                    None,
                )
                if event is not None:
                    facts.append(EntryFact(
                        route=route,
                        location_family=location.family,
                        location_timeframe=location_timeframe,
                        confirmation_at=event.confirmed_at,
                        location=location,
                    ))
    return _first_by_key(facts)


def _invalidated_before_entry(
    *,
    direction: str,
    invalidation: Decimal,
    raid_available_at: datetime,
    entry_at: datetime,
    bars: tuple[MinuteBar, ...],
    available_times: list[datetime],
) -> bool:
    start = bisect_left(available_times, raid_available_at)
    stop = bisect_right(available_times, entry_at)
    known = bars[start:stop]
    if direction == "BULLISH":
        return any(bar.low <= invalidation for bar in known)
    return any(bar.high >= invalidation for bar in known)


def _percentile(values: list[float], probability: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int((len(ordered) - 1) * probability + 0.999999)))
    return ordered[index]


def frequency_metrics(
    timestamps: Iterable[datetime], *, exposure_days: Decimal
) -> dict[str, Any]:
    ordered = sorted(set(timestamps))
    gaps = [
        (current - previous).total_seconds() / 3600
        for previous, current in zip(ordered, ordered[1:])
    ]
    annualized = (
        Decimal(len(ordered)) * Decimal("365") / exposure_days
        if exposure_days > 0
        else Decimal("0")
    )
    return {
        "distinct_confirmation_timestamps": len(ordered),
        "annualized_equivalent_distinct_timestamps": format(annualized.quantize(Decimal("0.01")), "f"),
        "median_interarrival_hours": round(median(gaps), 4) if gaps else None,
        "p90_interarrival_hours": round(_percentile(gaps, 0.90), 4) if gaps else None,
        "p95_interarrival_hours": round(_percentile(gaps, 0.95), 4) if gaps else None,
        "longest_drought_hours": round(max(gaps), 4) if gaps else None,
    }


def annotate_symbol(
    bars: tuple[MinuteBar, ...],
    definitions: dict[str, Any],
    *,
    symbol: str,
    partition: str,
    dataset_sha256: str,
    exposure_days: Decimal,
) -> dict[str, Any]:
    prepared = prepare_funnel_inputs(bars, symbol=symbol)
    contexts, excluded = opportunity_contexts(bars, definitions)
    swings, daily_bar_count = daily_structure(bars, symbol=symbol)
    minute_by_event = {bar.event_time: bar for bar in bars}
    available_times = [bar.available_at for bar in bars]
    assessed_at = max(available_times)
    stage = Counter()
    directions = Counter()
    trend_states = Counter()
    route_facts = Counter()
    valid_route_plans = Counter()
    lifecycle = Counter()
    opportunity_terminal = Counter()
    room = Counter()
    reasons = Counter()
    feasible_times: list[datetime] = []
    plan_variants = 0
    structurally_valid_variants = 0

    for context in contexts:
        opportunity = context.opportunity
        directions[opportunity.direction] += 1
        stage["base_opportunities"] += 1
        trend, _ = daily_trend_at(swings, opportunity.raid_available_at)
        trend_states[trend] += 1
        aligned = (
            trend == "BULLISH" and opportunity.direction == "BULLISH"
        ) or (
            trend == "BEARISH" and opportunity.direction == "BEARISH"
        )
        if trend == "UNRESOLVED":
            stage["daily_unresolved"] += 1
            opportunity_terminal["NO_TRADE"] += 1
            reasons["DAILY_TREND_UNRESOLVED"] += 1
            continue
        if not aligned:
            stage["daily_misaligned"] += 1
            opportunity_terminal["NO_TRADE"] += 1
            reasons["DAILY_TREND_MISALIGNED"] += 1
            continue
        stage["daily_aligned"] += 1
        facts = entry_facts_for_opportunity(opportunity, prepared)
        if not facts:
            stage["aligned_without_entry_fact"] += 1
            opportunity_terminal["EXPIRED"] += 1
            reasons["REFERENCE_ENTRY_AFTER_WINDOW"] += 1
            continue
        stage["aligned_with_entry_fact"] += 1
        valid_for_opportunity: list[datetime] = []
        terminal_for_opportunity = Counter()
        for fact in facts:
            plan_variants += 1
            route_facts[fact.route] += 1
            if fact.confirmation_at >= opportunity.window_end:
                lifecycle["EXPIRED"] += 1
                terminal_for_opportunity["EXPIRED"] += 1
                reasons["REFERENCE_ENTRY_AFTER_WINDOW"] += 1
                continue
            reference = minute_by_event.get(fact.confirmation_at)
            if reference is None:
                lifecycle["DATA_UNAVAILABLE"] += 1
                terminal_for_opportunity["DATA_UNAVAILABLE"] += 1
                reasons["REFERENCE_ENTRY_MINUTE_UNAVAILABLE"] += 1
                continue
            entry = reference.open
            invalidation = structural_invalidation(
                opportunity.direction,
                context.raid_extreme,
                fact.location.lower,
                fact.location.upper,
            )
            structurally_valid = (
                opportunity.direction == "BULLISH" and entry > invalidation
            ) or (
                opportunity.direction == "BEARISH" and entry < invalidation
            )
            if not structurally_valid:
                lifecycle["NO_TRADE"] += 1
                terminal_for_opportunity["NO_TRADE"] += 1
                reasons["STRUCTURAL_INVALIDATION_WRONG_SIDE"] += 1
                continue
            if _invalidated_before_entry(
                direction=opportunity.direction,
                invalidation=invalidation,
                raid_available_at=opportunity.raid_available_at,
                entry_at=fact.confirmation_at,
                bars=bars,
                available_times=available_times,
            ):
                lifecycle["INVALIDATED"] += 1
                terminal_for_opportunity["INVALIDATED"] += 1
                reasons["INVALIDATED_BEFORE_ENTRY"] += 1
                continue
            # Compute both frozen arms to prove geometry is available.  Prices
            # are intentionally not persisted in the aggregate report.
            target_price(opportunity.direction, entry, invalidation, Decimal("2"))
            target_price(opportunity.direction, entry, invalidation, Decimal("3"))
            current_room = room_label(
                opportunity.direction,
                entry,
                invalidation,
                context.opposite_asia_boundary,
            )
            current_lifecycle = lifecycle_state(
                reference_entry_at=fact.confirmation_at,
                assessed_at=assessed_at,
                window_end=opportunity.window_end,
                invalidated_before_entry=False,
                data_available=True,
            )
            structurally_valid_variants += 1
            valid_route_plans[fact.route] += 1
            room[current_room] += 1
            lifecycle[current_lifecycle] += 1
            if current_lifecycle == "MISSED":
                reasons["DO_NOT_CHASE_MISSED"] += 1
            terminal_for_opportunity[current_lifecycle] += 1
            valid_for_opportunity.append(fact.confirmation_at)

        if valid_for_opportunity:
            stage["aligned_with_structurally_valid_plan"] += 1
            opportunity_terminal["MISSED"] += 1
            feasible_times.append(min(valid_for_opportunity))
        else:
            stage["aligned_without_structurally_valid_plan"] += 1
            for state in ("DATA_UNAVAILABLE", "INVALIDATED", "EXPIRED", "NO_TRADE"):
                if terminal_for_opportunity[state]:
                    opportunity_terminal[state] += 1
                    break

    metrics = frequency_metrics(feasible_times, exposure_days=exposure_days)
    metrics["distinct_feasible_opportunities"] = len(feasible_times)
    metrics["annualized_equivalent_feasible_opportunities"] = format(
        (Decimal(len(feasible_times)) * Decimal("365") / exposure_days).quantize(Decimal("0.01")),
        "f",
    )
    return {
        "symbol": symbol,
        "partition": partition,
        "dataset_sha256": dataset_sha256,
        "dataset_rows": len(bars),
        "daily_closed_bars": daily_bar_count,
        "daily_confirmed_swings": len(swings),
        "excluded_dates": excluded,
        "stage_counts": dict(sorted(stage.items())),
        "direction_counts": dict(sorted(directions.items())),
        "daily_trend_counts": dict(sorted(trend_states.items())),
        "plan_variant_count": plan_variants,
        "structurally_valid_plan_variants": structurally_valid_variants,
        "entry_fact_variants_by_route": dict(sorted(route_facts.items())),
        "valid_plan_variants_by_route": dict(sorted(valid_route_plans.items())),
        "plan_lifecycle_counts": dict(sorted(lifecycle.items())),
        "opportunity_terminal_counts": dict(sorted(opportunity_terminal.items())),
        "target_room_labels": dict(sorted(room.items())),
        "reason_codes": dict(sorted(reasons.items())),
        "feasible_reference_times": [value.isoformat() for value in feasible_times],
        "frequency": metrics,
    }


def _sum_mapping(items: Iterable[dict[str, Any]], key: str) -> dict[str, int]:
    total: Counter[str] = Counter()
    for item in items:
        total.update(item[key])
    return dict(sorted(total.items()))


def summarize_partition(
    symbols: Iterable[str], per_symbol: dict[str, dict[str, Any]], *, exposure_days: Decimal
) -> dict[str, Any]:
    selected = tuple(symbols)
    items = [per_symbol[symbol] for symbol in selected]
    times = [
        datetime.fromisoformat(value)
        for item in items
        for value in item["feasible_reference_times"]
    ]
    feasible_by_symbol = {
        symbol: per_symbol[symbol]["frequency"]["distinct_feasible_opportunities"]
        for symbol in selected
    }
    total_feasible = sum(feasible_by_symbol.values())
    maximum_share = (
        max(feasible_by_symbol.values()) / total_feasible
        if total_feasible
        else None
    )
    frequency = frequency_metrics(times, exposure_days=exposure_days)
    frequency.update({
        "distinct_feasible_opportunities": total_feasible,
        "annualized_equivalent_feasible_opportunities": format(
            (Decimal(total_feasible) * Decimal("365") / exposure_days).quantize(Decimal("0.01")),
            "f",
        ),
        "maximum_symbol_share": round(maximum_share, 6) if maximum_share is not None else None,
        "feasible_opportunities_by_symbol": feasible_by_symbol,
    })
    return {
        "symbols": list(selected),
        "symbol_count": len(selected),
        "stage_counts": _sum_mapping(items, "stage_counts"),
        "direction_counts": _sum_mapping(items, "direction_counts"),
        "daily_trend_counts": _sum_mapping(items, "daily_trend_counts"),
        "plan_variant_count": sum(item["plan_variant_count"] for item in items),
        "structurally_valid_plan_variants": sum(
            item["structurally_valid_plan_variants"] for item in items
        ),
        "entry_fact_variants_by_route": _sum_mapping(items, "entry_fact_variants_by_route"),
        "valid_plan_variants_by_route": _sum_mapping(items, "valid_plan_variants_by_route"),
        "plan_lifecycle_counts": _sum_mapping(items, "plan_lifecycle_counts"),
        "opportunity_terminal_counts": _sum_mapping(items, "opportunity_terminal_counts"),
        "target_room_labels": _sum_mapping(items, "target_room_labels"),
        "reason_codes": _sum_mapping(items, "reason_codes"),
        "frequency": frequency,
    }


def build_report(*, checkpoint_dir: Path = DEFAULT_CHECKPOINT_DIR) -> dict[str, Any]:
    definitions = json.loads(DEFINITIONS_PATH.read_text(encoding="utf-8"))
    cohort = json.loads(COHORT_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(COHORT_MANIFEST_PATH.read_text(encoding="utf-8"))
    semantics = json.loads(TRADE_PLAN_PATH.read_text(encoding="utf-8"))
    if semantics["gates"].get("blind_feasibility_annotation_authorized") is not True:
        raise RuntimeError("blind feasibility annotation is not authorized")
    if semantics["gates"].get("outcome_replay_authorized") is not False:
        raise RuntimeError("outcome replay must remain disabled")
    symbols = tuple(cohort["selection"]["symbols"])
    development = tuple(cohort["selection"]["development_symbols"])
    held_out = tuple(cohort["selection"]["held_out_symbols"])
    start = datetime.fromisoformat(cohort["window"]["start_utc"].replace("Z", "+00:00"))
    end = datetime.fromisoformat(cohort["window"]["end_utc"].replace("Z", "+00:00"))
    exposure_days = Decimal(str((end - start).total_seconds())) / Decimal("86400")
    per_symbol: dict[str, dict[str, Any]] = {}
    for index, symbol in enumerate(symbols, start=1):
        dataset = manifest["datasets"][symbol]
        path = ROOT / dataset["path"]
        if _sha256(path) != dataset["sha256"]:
            raise RuntimeError(f"dataset hash mismatch: {symbol}")
        analysis_key = _analysis_key(symbol, dataset["sha256"])
        checkpoint_path = checkpoint_dir / f"{symbol.lower()}.json"
        checkpoint = _load_checkpoint(checkpoint_path, analysis_key)
        if checkpoint is not None:
            per_symbol[symbol] = checkpoint
            print(f"[{index:02d}/{len(symbols)}] {symbol}: resumed checkpoint", file=sys.stderr, flush=True)
            continue
        bars = load_bars(path)
        result = annotate_symbol(
            bars,
            definitions,
            symbol=symbol,
            partition="DEVELOPMENT" if symbol in development else "HELD_OUT",
            dataset_sha256=dataset["sha256"],
            exposure_days=exposure_days,
        )
        per_symbol[symbol] = result
        _write_checkpoint(checkpoint_path, analysis_key, result)
        print(
            f"[{index:02d}/{len(symbols)}] {symbol}: "
            f"{result['frequency']['distinct_feasible_opportunities']} feasible blind opportunities",
            file=sys.stderr,
            flush=True,
        )
        del bars, result
        gc.collect()

    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "BLIND_TRADE_PLAN_FEASIBILITY_COMPLETE",
        "authority": "OFFLINE_BLIND_FEASIBILITY_ONLY",
        "input_hashes": {
            "cohort_sha256": _sha256(COHORT_PATH),
            "cohort_manifest_sha256": _sha256(COHORT_MANIFEST_PATH),
            "definitions_sha256": _sha256(DEFINITIONS_PATH),
            "trade_plan_semantics_sha256": _sha256(TRADE_PLAN_PATH),
        },
        "cohort_id": cohort["contract_id"],
        "window": cohort["window"],
        "per_symbol": per_symbol,
        "partitions": {
            "DEVELOPMENT": summarize_partition(development, per_symbol, exposure_days=exposure_days),
            "HELD_OUT": summarize_partition(held_out, per_symbol, exposure_days=exposure_days),
            "ALL": summarize_partition(symbols, per_symbol, exposure_days=exposure_days),
        },
        "causality_matrix": {
            "session_range": "available only after every contiguous source minute closes",
            "raid": "available only at the closed raid minute",
            "location": "created no later than the confirmation bar event time",
            "swing": "available only after the final right-hand bar closes",
            "choch_mss": "available only at the breaking candle close",
            "daily_trend": "uses only Daily swings confirmed by raid_available_at",
            "reference_entry": "first contiguous 1m open at confirmation available_at; not a fill",
            "invalidation": "uses only the known raid extreme and touched location boundary",
            "targets": "parallel mechanical 2R/3R geometry only; no outcome inspection",
        },
        "historical_lifecycle_note": (
            "The offline dataset is assessed after its final bar, so otherwise reachable historical plans are terminal MISSED/do-not-chase facts, never live PROPOSED orders."
        ),
        "held_out_usage": "BLIND_FEASIBILITY_ONLY_NO_OUTCOMES_NO_SELECTION",
        "historical_execution_costs_available": False,
        "reference_entry_is_fill_claim": False,
        "outcomes_computed": False,
        "pnl_computed": False,
        "route_selected": False,
        "target_selected": False,
        "clock_selected": False,
        "quality_label_selected": False,
        "symbol_selected": False,
        "risk_sizing_authorized": False,
        "strategy_decisions_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
        "next_gate": "ROADMAP_WIDE_RISK_AUDIT_BEFORE_OUTCOME_PROTOCOL",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--checkpoint-dir", type=Path, default=DEFAULT_CHECKPOINT_DIR)
    args = parser.parse_args()
    payload = json.dumps(build_report(checkpoint_dir=args.checkpoint_dir), indent=2, sort_keys=True) + "\n"
    args.output.write_text(payload, encoding="utf-8")
    print(f"wrote blind trade-plan feasibility report to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
