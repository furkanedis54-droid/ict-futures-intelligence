"""Pure causal primitives for EXP-0045 outcome-blind feasibility.

Every decision is evaluated at an explicit UTC availability cutoff. These
helpers do not read returns, simulate exits, select subgroups, or mutate the
running shadow system.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Sequence

from core.domain import (
    Candlestick,
    DealingRange,
    FVGType,
    FairValueGap,
    MarketTrend,
    StructureBreak,
    SwingPoint,
    SwingType,
)


FOUR_HOURS = timedelta(hours=4)
ENTRY_WINDOW = timedelta(hours=24)
ONE_HOUR = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class DisplacementFact:
    direction: MarketTrend
    dealing_range: DealingRange
    broken_swing: SwingPoint
    candle: Candlestick


@dataclass(frozen=True, slots=True)
class EntryFact:
    lifecycle: str
    reason: str
    decision_at: datetime
    touch_at: datetime | None = None
    rejection_candle: Candlestick | None = None
    entry: float | None = None
    invalidation: float | None = None
    destination: float | None = None
    raw_rr: float | None = None
    live_rr: float | None = None


def latest_daily_direction(
    daily_breaks: Iterable[StructureBreak], *, symbol: str, as_of: datetime
) -> MarketTrend | None:
    eligible = [
        item
        for item in daily_breaks
        if item.symbol == symbol
        and item.timeframe == "1d"
        and item.confirmed_at <= as_of
    ]
    if not eligible:
        return None
    latest_at = max(item.confirmed_at for item in eligible)
    directions = {item.direction for item in eligible if item.confirmed_at == latest_at}
    return next(iter(directions)) if len(directions) == 1 else None


def _latest_unique_swing(
    swings: Iterable[SwingPoint],
    *,
    symbol: str,
    timeframe: str,
    swing_type: SwingType,
    as_of: datetime,
    event_before: datetime | None = None,
) -> SwingPoint | None:
    eligible = [
        item
        for item in swings
        if item.symbol == symbol
        and item.timeframe == timeframe
        and item.swing_type is swing_type
        and item.confirmed_at <= as_of
        and (event_before is None or item.event_time < event_before)
    ]
    if not eligible:
        return None
    latest_event = max(item.event_time for item in eligible)
    latest = [item for item in eligible if item.event_time == latest_event]
    if len({item.price for item in latest}) != 1:
        return None
    return max(latest, key=lambda item: (item.confirmed_at, item.bar_index))


def causal_daily_dealing_range(
    daily_swings: Iterable[SwingPoint],
    direction: MarketTrend,
    *,
    symbol: str,
    as_of: datetime,
) -> DealingRange | None:
    """Freeze the latest causal directional Daily leg at ``as_of``."""
    if direction is MarketTrend.NEUTRAL:
        return None
    swings = tuple(daily_swings)
    endpoint_type = (
        SwingType.SWING_HIGH
        if direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    anchor_type = (
        SwingType.SWING_LOW
        if direction is MarketTrend.BULLISH
        else SwingType.SWING_HIGH
    )
    endpoint = _latest_unique_swing(
        swings,
        symbol=symbol,
        timeframe="1d",
        swing_type=endpoint_type,
        as_of=as_of,
    )
    if endpoint is None:
        return None
    anchor = _latest_unique_swing(
        swings,
        symbol=symbol,
        timeframe="1d",
        swing_type=anchor_type,
        as_of=as_of,
        event_before=endpoint.event_time,
    )
    if anchor is None:
        return None
    high = endpoint if endpoint_type is SwingType.SWING_HIGH else anchor
    low = endpoint if endpoint_type is SwingType.SWING_LOW else anchor
    if high.price <= low.price:
        return None
    return DealingRange(
        symbol=symbol,
        timeframe="1d",
        high_swing=high,
        low_swing=low,
        equilibrium_price=(high.price + low.price) / 2,
        event_time=max(high.event_time, low.event_time),
        confirmed_at=max(high.confirmed_at, low.confirmed_at),
    )


def confirm_internal_displacement(
    candle: Candlestick,
    dealing_range: DealingRange,
    direction: MarketTrend,
    four_hour_swings: Iterable[SwingPoint],
    daily_breaks: Iterable[StructureBreak],
    *,
    as_of: datetime,
) -> DisplacementFact | None:
    """Confirm a directional internal 4H break using facts known at bar open."""
    if (
        direction is MarketTrend.NEUTRAL
        or candle.symbol != dealing_range.symbol
        or candle.timeframe != "4h"
        or candle.available_at > as_of
        or dealing_range.confirmed_at > candle.event_time
        or latest_daily_direction(
            daily_breaks, symbol=candle.symbol, as_of=candle.event_time
        )
        is not direction
        or not (
            dealing_range.low_swing.price
            < candle.close
            < dealing_range.high_swing.price
        )
    ):
        return None
    wanted = (
        SwingType.SWING_HIGH
        if direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    anchor = _latest_unique_swing(
        four_hour_swings,
        symbol=candle.symbol,
        timeframe="4h",
        swing_type=wanted,
        as_of=candle.event_time,
        event_before=candle.event_time,
    )
    if anchor is None:
        return None
    displaced = (
        candle.close > candle.open and candle.close > anchor.price
        if direction is MarketTrend.BULLISH
        else candle.close < candle.open and candle.close < anchor.price
    )
    return DisplacementFact(direction, dealing_range, anchor, candle) if displaced else None


def owned_four_hour_fvg(
    displacement: DisplacementFact,
    gaps: Iterable[FairValueGap],
    *,
    as_of: datetime,
) -> FairValueGap | None:
    """Return the unique FVG for which the displacement is the middle bar."""
    wanted = (
        FVGType.BULLISH
        if displacement.direction is MarketTrend.BULLISH
        else FVGType.BEARISH
    )
    created_at = displacement.candle.available_at + FOUR_HOURS
    if created_at > as_of:
        return None
    matches = [
        gap
        for gap in gaps
        if gap.symbol == displacement.candle.symbol
        and gap.timeframe == "4h"
        and gap.fvg_type is wanted
        and gap.created_at == created_at
    ]
    unique_bounds = {(gap.bottom_price, gap.top_price) for gap in matches}
    if len(unique_bounds) != 1:
        return None
    return matches[0]


def fvg_in_correct_value_half(
    gap: FairValueGap, dealing_range: DealingRange, direction: MarketTrend
) -> bool:
    if gap.symbol != dealing_range.symbol or gap.timeframe != "4h":
        return False
    if direction is MarketTrend.BULLISH and gap.fvg_type is FVGType.BULLISH:
        return (
            dealing_range.low_swing.price
            <= gap.bottom_price
            < gap.top_price
            <= dealing_range.equilibrium_price
        )
    if direction is MarketTrend.BEARISH and gap.fvg_type is FVGType.BEARISH:
        return (
            dealing_range.equilibrium_price
            <= gap.bottom_price
            < gap.top_price
            <= dealing_range.high_swing.price
        )
    return False


def candidate_key(displacement: DisplacementFact, gap: FairValueGap) -> tuple:
    range_ = displacement.dealing_range
    return (
        gap.symbol,
        displacement.direction.value,
        range_.low_swing.event_time,
        range_.high_swing.event_time,
        displacement.candle.event_time,
        gap.created_at,
    )


def _touches(gap: FairValueGap, bar: Candlestick) -> bool:
    return (
        bar.low <= gap.top_price
        if gap.fvg_type is FVGType.BULLISH
        else bar.high >= gap.bottom_price
    )


def _fully_mitigates(gap: FairValueGap, bar: Candlestick) -> bool:
    return (
        bar.low <= gap.bottom_price
        if gap.fvg_type is FVGType.BULLISH
        else bar.high >= gap.top_price
    )


def _rejects(gap: FairValueGap, bar: Candlestick) -> bool:
    return (
        bar.close > gap.top_price and bar.close > bar.open
        if gap.fvg_type is FVGType.BULLISH
        else bar.close < gap.bottom_price and bar.close < bar.open
    )


def _range_accepted(
    displacement: DisplacementFact,
    four_hour_bars: Iterable[Candlestick],
    *,
    as_of: datetime,
) -> bool:
    range_ = displacement.dealing_range
    return any(
        bar.symbol == displacement.candle.symbol
        and bar.timeframe == "4h"
        and bar.event_time >= displacement.candle.event_time
        and bar.available_at <= as_of
        and not (range_.low_swing.price < bar.close < range_.high_swing.price)
        for bar in four_hour_bars
    )


def _result(lifecycle: str, reason: str, decision_at: datetime, **kwargs) -> EntryFact:
    return EntryFact(lifecycle, reason, decision_at, **kwargs)


def assess_h1_entry(
    displacement: DisplacementFact,
    gap: FairValueGap,
    h1_bars: Sequence[Candlestick],
    four_hour_bars: Sequence[Candlestick],
    daily_swings: Iterable[SwingPoint],
    daily_breaks: Iterable[StructureBreak],
    *,
    as_of: datetime,
    adverse_slippage: float = 0.0002,
    minimum_live_rr: float = 1.5,
) -> EntryFact:
    """Assess only the first causal H1 repricing and closed rejection."""
    start = gap.created_at
    deadline = start + ENTRY_WINDOW
    if as_of < start:
        return _result("WAIT", "PENDING_FVG_AVAILABILITY", as_of)
    observation_end = min(as_of, deadline)
    bars = sorted(
        (
            bar
            for bar in h1_bars
            if bar.symbol == gap.symbol
            and bar.timeframe == "1h"
            and bar.event_time >= start
            and bar.available_at <= observation_end
        ),
        key=lambda item: (item.event_time, item.available_at),
    )
    expected = start
    for bar in bars:
        if bar.event_time != expected:
            return _result("NO_TRADE", "DATA_UNAVAILABLE", bar.available_at)
        expected += ONE_HOUR
        if latest_daily_direction(
            daily_breaks, symbol=gap.symbol, as_of=bar.available_at
        ) is not displacement.direction:
            return _result(
                "NO_TRADE", "DAILY_DIRECTION_CHANGED_BEFORE_ENTRY", bar.available_at
            )
        if _range_accepted(displacement, four_hour_bars, as_of=bar.available_at):
            return _result(
                "NO_TRADE", "EXTERNAL_RANGE_ACCEPTANCE_INVALIDATED", bar.available_at
            )
        if not _touches(gap, bar):
            continue
        touch_at = bar.available_at
        if _fully_mitigates(gap, bar):
            return _result(
                "NO_TRADE", "4H_FVG_FULLY_MITIGATED", bar.available_at, touch_at=touch_at
            )
        if not _rejects(gap, bar):
            return _result(
                "NO_TRADE", "H1_REJECTION_NOT_CONFIRMED", bar.available_at, touch_at=touch_at
            )
        entry = bar.close
        stop = (
            gap.bottom_price
            if displacement.direction is MarketTrend.BULLISH
            else gap.top_price
        )
        wanted = (
            SwingType.SWING_HIGH
            if displacement.direction is MarketTrend.BULLISH
            else SwingType.SWING_LOW
        )
        destinations = [
            item
            for item in daily_swings
            if item.symbol == gap.symbol
            and item.timeframe == "1d"
            and item.swing_type is wanted
            and item.confirmed_at <= bar.available_at
            and (
                item.price > entry
                if wanted is SwingType.SWING_HIGH
                else item.price < entry
            )
        ]
        if not destinations:
            return _result(
                "NO_TRADE",
                "DAILY_EXTERNAL_DESTINATION_UNAVAILABLE",
                bar.available_at,
                touch_at=touch_at,
                rejection_candle=bar,
            )
        destination = (
            min(item.price for item in destinations)
            if wanted is SwingType.SWING_HIGH
            else max(item.price for item in destinations)
        )
        valid = (
            stop < entry < destination
            if displacement.direction is MarketTrend.BULLISH
            else destination < entry < stop
        )
        if not valid:
            return _result(
                "NO_TRADE",
                "CONFIRMATION_GEOMETRY_INVALID",
                bar.available_at,
                touch_at=touch_at,
                rejection_candle=bar,
            )
        raw_rr = abs(destination - entry) / abs(entry - stop)
        filled = (
            entry * (1 + adverse_slippage)
            if displacement.direction is MarketTrend.BULLISH
            else entry * (1 - adverse_slippage)
        )
        live_rr = abs(destination - filled) / abs(filled - stop)
        details = {
            "touch_at": touch_at,
            "rejection_candle": bar,
            "entry": entry,
            "invalidation": stop,
            "destination": destination,
            "raw_rr": raw_rr,
            "live_rr": live_rr,
        }
        if live_rr < minimum_live_rr:
            return _result(
                "NO_TRADE", "INSUFFICIENT_NET_TARGET_ROOM", bar.available_at, **details
            )
        return _result(
            "EXECUTABLE_REFERENCE", "ENTRY_CONFIRMED", bar.available_at, **details
        )

    if observation_end >= expected + ONE_HOUR:
        return _result("NO_TRADE", "DATA_UNAVAILABLE", observation_end)
    if as_of < deadline:
        return _result("WAIT", "PENDING_FIRST_REPRICING", as_of)
    return _result("NO_TRADE", "THESIS_EXPIRED", deadline)
