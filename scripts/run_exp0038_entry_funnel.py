"""Extend EXP-0038's outcome-blind funnel through location and entry facts."""

from __future__ import annotations

import hashlib
import json
from bisect import bisect_right
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo

from core.domain import Candlestick, MarketTrend, StructureBreakType
from data.aggregation import TimeframeAggregator
from engine.structure import StructureBreakDetector, SwingDetector

try:
    from scripts.run_exp0038_blind_annotation import (
        MinuteBar,
        SessionRange,
        _local_dates,
        _observation_end,
        build_session_range,
        first_raids,
        load_bars,
    )
    from scripts.validate_exp0038_entry_semantics import is_wick_rejection
except ModuleNotFoundError:  # Direct ``python scripts/...`` execution.
    from run_exp0038_blind_annotation import (
        MinuteBar,
        SessionRange,
        _local_dates,
        _observation_end,
        build_session_range,
        first_raids,
        load_bars,
    )
    from validate_exp0038_entry_semantics import is_wick_rejection


ROOT = Path(__file__).resolve().parents[1]
DEFINITIONS_PATH = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/definitions_v1.json"
SEMANTICS_PATH = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/entry_semantics_v1.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True, slots=True)
class ResearchLocation:
    family: str
    timeframe: str
    direction: str
    lower: Decimal
    upper: Decimal
    created_at: datetime
    source_event_time: datetime
    impulse_event_time: datetime
    first_touch_at: datetime | None = None
    resolved_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class Opportunity:
    local_date: date
    raid_side: str
    direction: str
    raid_available_at: datetime
    window_end: datetime


def to_candles(bars: Iterable[MinuteBar], *, symbol: str = "BTCUSDT") -> list[Candlestick]:
    return [
        Candlestick(
            symbol=symbol,
            timeframe="1m",
            event_time=bar.event_time,
            available_at=bar.available_at,
            open=float(bar.open),
            high=float(bar.high),
            low=float(bar.low),
            close=float(bar.close),
            volume=float(bar.volume),
        )
        for bar in bars
    ]


def raw_fvg_locations(candles: list[Candlestick]) -> list[ResearchLocation]:
    locations: list[ResearchLocation] = []
    for first, second, third in zip(candles, candles[1:], candles[2:]):
        if third.low > first.high:
            locations.append(ResearchLocation(
                family="CAUSAL_FVG_V1",
                timeframe=third.timeframe,
                direction="BULLISH",
                lower=Decimal(str(first.high)),
                upper=Decimal(str(third.low)),
                created_at=third.available_at,
                source_event_time=third.event_time,
                impulse_event_time=second.event_time,
            ))
        elif third.high < first.low:
            locations.append(ResearchLocation(
                family="CAUSAL_FVG_V1",
                timeframe=third.timeframe,
                direction="BEARISH",
                lower=Decimal(str(third.high)),
                upper=Decimal(str(first.low)),
                created_at=third.available_at,
                source_event_time=third.event_time,
                impulse_event_time=second.event_time,
            ))
    return _resolve_locations(locations, candles)


def raw_order_block_locations(
    candles: list[Candlestick], breaks: list[Any]
) -> list[ResearchLocation]:
    indexes = {candle: index for index, candle in enumerate(candles)}
    locations: list[ResearchLocation] = []
    for event in breaks:
        break_index = indexes[event.breaking_candle]
        expected_bearish_source = event.direction is MarketTrend.BULLISH
        source = next((
            candle
            for candle in reversed(candles[:break_index])
            if (candle.close < candle.open) == expected_bearish_source
            and candle.close != candle.open
        ), None)
        if source is None:
            continue
        locations.append(ResearchLocation(
            family="STRUCTURE_BREAK_ORDER_BLOCK_V1",
            timeframe=source.timeframe,
            direction=event.direction.value,
            lower=Decimal(str(source.low)),
            upper=Decimal(str(source.high)),
            created_at=event.confirmed_at,
            source_event_time=source.event_time,
            impulse_event_time=event.breaking_candle.event_time,
        ))
    return _resolve_locations(locations, candles)


def _resolve_locations(
    locations: list[ResearchLocation], candles: list[Candlestick]
) -> list[ResearchLocation]:
    resolved: list[ResearchLocation] = []
    available_times = [candle.available_at for candle in candles]
    for location in locations:
        current = location
        start = bisect_right(available_times, location.created_at)
        for position in range(start, len(candles)):
            candle = candles[position]
            low = Decimal(str(candle.low))
            high = Decimal(str(candle.high))
            close = Decimal(str(candle.close))
            overlaps = high >= location.lower and low <= location.upper
            invalidated = (
                location.direction == "BULLISH" and close < location.lower
            ) or (
                location.direction == "BEARISH" and close > location.upper
            )
            if overlaps or invalidated:
                current = replace(
                    location,
                    first_touch_at=candle.available_at if overlaps else None,
                    resolved_at=candle.available_at,
                )
                break
        resolved.append(current)
    return resolved


def structure_events(candles: list[Candlestick]) -> list[Any]:
    swings = SwingDetector(left_bars=2, right_bars=2).detect_swings(candles)
    return StructureBreakDetector().detect_breaks(
        candles, swings, resolve_overlaps=True
    )


def opportunities(
    bars: tuple[MinuteBar, ...], definitions: dict[str, Any]
) -> tuple[list[Opportunity], dict[str, int]]:
    sessions = definitions["session_interpretations"]
    asia = next(item for item in sessions if item.get("selected_for_blind_annotation") is True)
    evaluated_at = max(bar.available_at for bar in bars)
    bar_index = {bar.event_time: bar for bar in bars}
    result: list[Opportunity] = []
    excluded = {"DUAL_RAID_AMBIGUOUS": 0, "NO_RAID": 0, "INCOMPLETE_SESSION": 0}
    for local_date in _local_dates(bars, asia["timezone"]):
        session_range = build_session_range(
            bars, local_date, asia, evaluated_at=evaluated_at, bar_index=bar_index
        )
        if session_range is None:
            excluded["INCOMPLETE_SESSION"] += 1
            continue
        facts = first_raids(
            bars,
            session_range,
            observation_end_utc=_observation_end(local_date, asia),
            evaluated_at=evaluated_at,
            bar_index=bar_index,
        )
        if len(facts) == 2:
            excluded["DUAL_RAID_AMBIGUOUS"] += 1
            continue
        if not facts:
            excluded["NO_RAID"] += 1
            continue
        fact = facts[0]
        result.append(Opportunity(
            local_date=local_date,
            raid_side=fact.side,
            direction="BULLISH" if fact.side == "LOW" else "BEARISH",
            raid_available_at=fact.available_at,
            window_end=_observation_end(local_date, asia),
        ))
    return result, excluded


def _touches_for_opportunity(
    opportunity: Opportunity,
    candles: list[Candlestick],
    locations: list[ResearchLocation],
) -> list[tuple[ResearchLocation, Candlestick]]:
    by_close = {candle.available_at: candle for candle in candles}
    lookback = timedelta(hours=24)
    touches = []
    for location in locations:
        if location.direction != opportunity.direction or location.first_touch_at is None:
            continue
        candle = by_close.get(location.first_touch_at)
        if candle is None:
            continue
        if not (opportunity.raid_available_at <= candle.available_at <= opportunity.window_end):
            continue
        if location.created_at > candle.event_time:
            continue
        if location.created_at < candle.event_time - lookback:
            continue
        touches.append((location, candle))
    return touches


def _route_summary(
    opportunity_set: list[Opportunity],
    candles_by_timeframe: dict[str, list[Candlestick]],
    locations_by_timeframe: dict[str, list[ResearchLocation]],
    breaks_by_timeframe: dict[str, list[Any]],
) -> dict[str, Any]:
    families = ("CAUSAL_FVG_V1", "STRUCTURE_BREAK_ORDER_BLOCK_V1")
    counters = {
        "opportunities_with_fvg_touch": 0,
        "opportunities_with_order_block_touch": 0,
        "opportunities_with_both_location_families": 0,
        "wick_rejection_5m": 0,
        "wick_rejection_15m": 0,
        "choch_5m": 0,
        "choch_1m_legacy": 0,
        "any_entry_fact": 0,
        "no_entry_fact": 0,
    }
    attribution = {
        route: {family: 0 for family in families}
        for route in ("WICK_REJECTION_5M", "WICK_REJECTION_15M", "CHOCH_5M", "CHOCH_1M_LEGACY")
    }
    for opportunity in opportunity_set:
        touches: dict[str, list[tuple[ResearchLocation, Candlestick]]] = {}
        touched_families: set[str] = set()
        for timeframe in ("5m", "15m"):
            current = _touches_for_opportunity(
                opportunity,
                candles_by_timeframe[timeframe],
                locations_by_timeframe[timeframe],
            )
            touches[timeframe] = current
            touched_families.update(location.family for location, _ in current)
        if "CAUSAL_FVG_V1" in touched_families:
            counters["opportunities_with_fvg_touch"] += 1
        if "STRUCTURE_BREAK_ORDER_BLOCK_V1" in touched_families:
            counters["opportunities_with_order_block_touch"] += 1
        if len(touched_families) == 2:
            counters["opportunities_with_both_location_families"] += 1

        route_hit = False
        for timeframe in ("5m", "15m"):
            route = f"WICK_REJECTION_{timeframe.upper()}"
            matched_families = {
                location.family
                for location, candle in touches[timeframe]
                if is_wick_rejection(
                    open_price=Decimal(str(candle.open)),
                    high=Decimal(str(candle.high)),
                    low=Decimal(str(candle.low)),
                    close=Decimal(str(candle.close)),
                    direction=opportunity.direction,
                )
            }
            if matched_families:
                counters[f"wick_rejection_{timeframe}"] += 1
                route_hit = True
                for family in matched_families:
                    attribution[route][family] += 1

        touch_times_5m = {
            family: min(
                (candle.available_at for location, candle in touches["5m"] if location.family == family),
                default=None,
            )
            for family in families
        }
        choch_5m_families = set()
        for event in breaks_by_timeframe["5m"]:
            if event.break_type is not StructureBreakType.MSS or event.direction.value != opportunity.direction:
                continue
            if not (opportunity.raid_available_at <= event.confirmed_at <= opportunity.window_end):
                continue
            for family, touch_time in touch_times_5m.items():
                if touch_time is not None and touch_time <= event.confirmed_at:
                    choch_5m_families.add(family)
            if choch_5m_families:
                break
        if choch_5m_families:
            counters["choch_5m"] += 1
            route_hit = True
            for family in choch_5m_families:
                attribution["CHOCH_5M"][family] += 1

        any_touch_times = {
            family: min(
                (
                    candle.available_at
                    for timeframe in ("5m", "15m")
                    for location, candle in touches[timeframe]
                    if location.family == family
                ),
                default=None,
            )
            for family in families
        }
        choch_1m_families = set()
        for event in breaks_by_timeframe["1m"]:
            if event.break_type is not StructureBreakType.MSS or event.direction.value != opportunity.direction:
                continue
            if not (opportunity.raid_available_at <= event.confirmed_at <= opportunity.window_end):
                continue
            for family, touch_time in any_touch_times.items():
                if touch_time is not None and touch_time <= event.confirmed_at:
                    choch_1m_families.add(family)
            if choch_1m_families:
                break
        if choch_1m_families:
            counters["choch_1m_legacy"] += 1
            route_hit = True
            for family in choch_1m_families:
                attribution["CHOCH_1M_LEGACY"][family] += 1

        counters["any_entry_fact" if route_hit else "no_entry_fact"] += 1
    return {"counts": counters, "location_family_attribution": attribution}


def prepare_funnel_inputs(
    bars: tuple[MinuteBar, ...], *, symbol: str = "BTCUSDT"
) -> dict[str, Any]:
    """Build reusable causal structure/location facts for blind reports."""
    one_minute = to_candles(bars, symbol=symbol)
    aggregator = TimeframeAggregator()
    candles_by_timeframe = {
        "1m": one_minute,
        "5m": aggregator.aggregate_candles(one_minute, "5m"),
        "15m": aggregator.aggregate_candles(one_minute, "15m"),
    }
    breaks_by_timeframe = {
        timeframe: structure_events(candles)
        for timeframe, candles in candles_by_timeframe.items()
    }
    locations_by_timeframe = {}
    raw_counts = {}
    for timeframe in ("5m", "15m"):
        candles = candles_by_timeframe[timeframe]
        fvgs = raw_fvg_locations(candles)
        blocks = raw_order_block_locations(candles, breaks_by_timeframe[timeframe])
        locations_by_timeframe[timeframe] = [*fvgs, *blocks]
        raw_counts[timeframe] = {
            "closed_bars": len(candles),
            "fvg_locations": len(fvgs),
            "order_block_locations": len(blocks),
            "mss_events": sum(
                event.break_type is StructureBreakType.MSS
                for event in breaks_by_timeframe[timeframe]
            ),
        }
    raw_counts["1m"] = {
        "closed_bars": len(one_minute),
        "mss_events": sum(
            event.break_type is StructureBreakType.MSS
            for event in breaks_by_timeframe["1m"]
        ),
    }
    return {
        "candles_by_timeframe": candles_by_timeframe,
        "breaks_by_timeframe": breaks_by_timeframe,
        "locations_by_timeframe": locations_by_timeframe,
        "raw_counts": raw_counts,
    }


def evaluate_funnel(
    bars: tuple[MinuteBar, ...],
    definitions: dict[str, Any],
    *,
    symbol: str | None = None,
    dataset_path: Path | None = None,
    prepared: dict[str, Any] | None = None,
    opportunity_bundle: tuple[list[Opportunity], dict[str, int]] | None = None,
) -> dict[str, Any]:
    source_path = dataset_path or ROOT / "data/btc_1m.csv"
    current = prepared or prepare_funnel_inputs(bars, symbol=symbol or "BTCUSDT")
    candles_by_timeframe = current["candles_by_timeframe"]
    breaks_by_timeframe = current["breaks_by_timeframe"]
    locations_by_timeframe = current["locations_by_timeframe"]
    raw_counts = current["raw_counts"]
    opportunity_set, excluded = opportunity_bundle or opportunities(bars, definitions)
    summary = _route_summary(
        opportunity_set,
        candles_by_timeframe,
        locations_by_timeframe,
        breaks_by_timeframe,
    )
    entry_fact_rate = (
        Decimal(summary["counts"]["any_entry_fact"]) / Decimal(len(opportunity_set))
    ).quantize(Decimal("0.0001"))
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "BLIND_ENTRY_FACT_FUNNEL_COMPLETE_SATURATION_REVIEW_REQUIRED",
        "authority": "OFFLINE_OBSERVATION_ONLY",
        "input_hashes": {
            "dataset_sha256": _sha256(source_path),
            "definitions_sha256": _sha256(DEFINITIONS_PATH),
            "entry_semantics_sha256": _sha256(SEMANTICS_PATH),
        },
        "dataset_rows": len(bars),
        **({"symbol": symbol} if symbol is not None else {}),
        "base_opportunities": len(opportunity_set),
        "base_opportunity_rule": "single-sided first Asia raid; dual-raid dates excluded",
        "excluded_dates": excluded,
        "raw_observability": raw_counts,
        "funnel": summary,
        "entry_fact_rate": format(entry_fact_rate, "f"),
        "saturation_review_required": entry_fact_rate >= Decimal("0.90"),
        "architectural_interpretation": (
            "The registered location and confirmation facts are observable but nearly universal in this BTC sample. This is not edge evidence. Do not tune thresholds or reveal outcomes; add source-backed freshness, displacement, prior-liquidity, and DR/IDR-overlap quality labels without making them hard gates."
            if symbol is None
            else "The registered location and confirmation facts are observable. This is not edge evidence. Do not tune thresholds or reveal outcomes from this report."
        ),
        "outcome_or_trade_plan_outputs_computed": False,
        "variant_selected": False,
        "strategy_decisions_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
    }


def main() -> None:
    definitions = json.loads(DEFINITIONS_PATH.read_text(encoding="utf-8"))
    print(json.dumps(evaluate_funnel(load_bars(ROOT / "data/btc_1m.csv"), definitions), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
