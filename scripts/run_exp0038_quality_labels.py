"""Outcome-blind quality labels for EXP-0038 first-touch location facts."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from decimal import Decimal
from statistics import median
from typing import Any

from core.domain import Candlestick, SwingType
from data.aggregation import TimeframeAggregator
from engine.structure import SwingDetector

try:
    from scripts.run_exp0038_blind_annotation import (
        MinuteBar,
        _local_dates,
        build_session_range,
        load_bars,
    )
    from scripts.run_exp0038_entry_funnel import (
        DEFINITIONS_PATH,
        ROOT,
        ResearchLocation,
        _touches_for_opportunity,
        opportunities,
        raw_fvg_locations,
        raw_order_block_locations,
        structure_events,
        to_candles,
    )
except ModuleNotFoundError:  # Direct ``python scripts/...`` execution.
    from run_exp0038_blind_annotation import (
        MinuteBar,
        _local_dates,
        build_session_range,
        load_bars,
    )
    from run_exp0038_entry_funnel import (
        DEFINITIONS_PATH,
        ROOT,
        ResearchLocation,
        _touches_for_opportunity,
        opportunities,
        raw_fvg_locations,
        raw_order_block_locations,
        structure_events,
        to_candles,
    )


QUALITY_PATH = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/quality_labels_v1.json"
DATASET_PATH = ROOT / "data/btc_1m.csv"
ENTRY_SEMANTICS_PATH = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/entry_semantics_v1.json"


def _sha256(path: Any) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def freshness_band(location: ResearchLocation, touch: Candlestick) -> str:
    hours = Decimal(str((touch.event_time - location.created_at).total_seconds())) / Decimal("3600")
    if hours < 0 or hours > 24:
        return "OUT_OF_CONTRACT"
    if hours <= 4:
        return "LE_4H"
    if hours <= 12:
        return "GT_4H_LE_12H"
    return "GT_12H_LE_24H"


def _true_range(candle: Candlestick, previous: Candlestick) -> Decimal:
    high = Decimal(str(candle.high))
    low = Decimal(str(candle.low))
    previous_close = Decimal(str(previous.close))
    return max(high - low, abs(high - previous_close), abs(low - previous_close))


def displacement_band(
    location: ResearchLocation,
    candles: list[Candlestick],
) -> str:
    indexes = {candle.event_time: index for index, candle in enumerate(candles)}
    index = indexes.get(location.impulse_event_time)
    if index is None or index < 21:
        return "UNAVAILABLE"
    impulse = candles[index]
    prior_ranges = [
        _true_range(candles[position], candles[position - 1])
        for position in range(index - 20, index)
    ]
    typical = median(prior_ranges)
    if typical == 0:
        return "UNAVAILABLE"
    body = abs(Decimal(str(impulse.close)) - Decimal(str(impulse.open)))
    ratio = body / typical
    if ratio < Decimal("0.75"):
        return "LOW"
    if ratio < Decimal("1.50"):
        return "TYPICAL"
    return "ELEVATED"


def prior_liquidity_label(
    location: ResearchLocation,
    candles: list[Candlestick],
    swings: list[Any],
) -> str:
    indexes = {candle.event_time: index for index, candle in enumerate(candles)}
    creation_index = next(
        (index for index, candle in enumerate(candles) if candle.available_at == location.created_at),
        None,
    )
    if creation_index is None or creation_index < 1:
        return "UNAVAILABLE"
    start = max(0, creation_index - 11)
    required_type = SwingType.SWING_LOW if location.direction == "BULLISH" else SwingType.SWING_HIGH
    for candle in candles[start : creation_index + 1]:
        eligible = [
            swing
            for swing in swings
            if swing.swing_type is required_type
            and swing.confirmed_at <= candle.event_time
            and swing.event_time < candle.event_time
        ]
        if not eligible:
            continue
        latest = max(eligible, key=lambda item: (item.bar_index, item.confirmed_at))
        if location.direction == "BULLISH":
            if candle.low < latest.price and candle.close >= latest.price:
                return "PRESENT"
        elif candle.high > latest.price and candle.close <= latest.price:
            return "PRESENT"
    return "ABSENT"


def dr_idr_label(
    location: ResearchLocation,
    session_range: Any | None,
) -> str:
    if session_range is None:
        return "SESSION_UNAVAILABLE"
    if not (session_range.start_utc < location.created_at <= session_range.end_utc):
        return "OUTSIDE_OR_CREATED_ELSEWHERE"
    lower = location.lower
    upper = location.upper
    if lower >= session_range.wick_low and upper <= session_range.wick_high:
        if upper >= session_range.body_low and lower <= session_range.body_high:
            return "CREATED_IN_WINDOW_OVERLAPS_IDR"
        return "CREATED_IN_WINDOW_FULLY_INSIDE_DR"
    if upper >= session_range.wick_low and lower <= session_range.wick_high:
        return "CREATED_IN_WINDOW_OVERLAPS_DR"
    return "OUTSIDE_OR_CREATED_ELSEWHERE"


def annotate_quality(
    bars: tuple[MinuteBar, ...], definitions: dict[str, Any]
) -> dict[str, Any]:
    one_minute = to_candles(bars)
    aggregator = TimeframeAggregator()
    candles_by_timeframe = {
        timeframe: aggregator.aggregate_candles(one_minute, timeframe)
        for timeframe in ("5m", "15m")
    }
    swings_by_timeframe = {
        timeframe: SwingDetector(2, 2).detect_swings(candles)
        for timeframe, candles in candles_by_timeframe.items()
    }
    locations_by_timeframe = {}
    for timeframe, candles in candles_by_timeframe.items():
        breaks = structure_events(candles)
        locations_by_timeframe[timeframe] = [
            *raw_fvg_locations(candles),
            *raw_order_block_locations(candles, breaks),
        ]
    opportunity_set, excluded = opportunities(bars, definitions)
    london_candidates = [
        item for item in definitions["session_interpretations"]
        if item["role"] == "DR_IDR_WINDOW_CANDIDATE"
    ]
    evaluated_at = max(bar.available_at for bar in bars)
    session_ranges = {
        candidate["interpretation_id"]: {
            local_date: build_session_range(
                bars, local_date, candidate, evaluated_at=evaluated_at
            )
            for local_date in _local_dates(bars, candidate["timezone"])
        }
        for candidate in london_candidates
    }
    strata: dict[str, Any] = {}
    families = ("CAUSAL_FVG_V1", "STRUCTURE_BREAK_ORDER_BLOCK_V1")
    for timeframe in ("5m", "15m"):
        for family in families:
            freshness = Counter()
            displacement = Counter()
            liquidity = Counter()
            clock_labels = {
                candidate["interpretation_id"]: Counter()
                for candidate in london_candidates
            }
            touch_count = 0
            for opportunity in opportunity_set:
                matching = [
                    item for item in _touches_for_opportunity(
                        opportunity,
                        candles_by_timeframe[timeframe],
                        locations_by_timeframe[timeframe],
                    )
                    if item[0].family == family
                ]
                if not matching:
                    continue
                location, touch = min(
                    matching,
                    key=lambda item: (item[1].available_at, item[0].created_at),
                )
                touch_count += 1
                freshness[freshness_band(location, touch)] += 1
                displacement[displacement_band(location, candles_by_timeframe[timeframe])] += 1
                liquidity[prior_liquidity_label(
                    location,
                    candles_by_timeframe[timeframe],
                    swings_by_timeframe[timeframe],
                )] += 1
                for candidate in london_candidates:
                    clock_id = candidate["interpretation_id"]
                    label = dr_idr_label(
                        location,
                        session_ranges[clock_id].get(opportunity.local_date),
                    )
                    clock_labels[clock_id][label] += 1
            strata[f"{family}:{timeframe}"] = {
                "opportunities_with_first_touch": touch_count,
                "freshness_age_bands": dict(sorted(freshness.items())),
                "displacement_bands": dict(sorted(displacement.items())),
                "prior_liquidity": dict(sorted(liquidity.items())),
                "dr_idr_relationship": {
                    key: dict(sorted(value.items()))
                    for key, value in clock_labels.items()
                },
            }
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "BLIND_QUALITY_LABELS_COMPLETE",
        "authority": "OFFLINE_DESCRIPTIVE_LABELS_ONLY",
        "input_hashes": {
            "dataset_sha256": _sha256(DATASET_PATH),
            "definitions_sha256": _sha256(DEFINITIONS_PATH),
            "entry_semantics_sha256": _sha256(ENTRY_SEMANTICS_PATH),
            "quality_contract_sha256": _sha256(QUALITY_PATH),
        },
        "base_opportunities": len(opportunity_set),
        "excluded_dates": excluded,
        "unit": "first causal touch per opportunity, location family, and timeframe",
        "strata": strata,
        "hard_gate_applied": False,
        "composite_score_computed": False,
        "outcomes_computed": False,
        "strategy_decisions_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
    }


def main() -> None:
    definitions = json.loads(DEFINITIONS_PATH.read_text(encoding="utf-8"))
    print(json.dumps(annotate_quality(load_bars(DATASET_PATH), definitions), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
