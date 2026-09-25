"""Pure causal primitives for EXP-0044 blind annotation.

These helpers use only facts available at an explicit UTC cutoff. They do not
read returns, simulate exits, select subgroups, or mutate the shadow runtime.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Sequence

from core.domain import (
    Candlestick,
    FVGType,
    FairValueGap,
    MarketTrend,
    StructureBreak,
    SwingPoint,
    SwingType,
)


REVERSAL_WINDOW = timedelta(hours=24)
ENTRY_WINDOW = timedelta(hours=24)
ONE_HOUR = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class RaidFact:
    level: SwingPoint
    original_direction: MarketTrend
    reversal_direction: MarketTrend
    candle: Candlestick
    disposition: str
    extreme: float


@dataclass(frozen=True, slots=True)
class ReversalFact:
    raid: RaidFact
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


def reversal_direction(direction: MarketTrend) -> MarketTrend:
    if direction is MarketTrend.BULLISH:
        return MarketTrend.BEARISH
    if direction is MarketTrend.BEARISH:
        return MarketTrend.BULLISH
    raise ValueError("Daily direction cannot be neutral")


def latest_daily_direction(
    daily_breaks: Iterable[StructureBreak], *, symbol: str, as_of: datetime
) -> MarketTrend | None:
    """Return the unique latest Daily break known by ``as_of``."""
    eligible = [
        item for item in daily_breaks
        if item.symbol == symbol
        and item.timeframe == "1d"
        and item.confirmed_at <= as_of
    ]
    if not eligible:
        return None
    latest_at = max(item.confirmed_at for item in eligible)
    latest = [item for item in eligible if item.confirmed_at == latest_at]
    directions = {item.direction for item in latest}
    return next(iter(directions)) if len(directions) == 1 else None


def first_daily_level_raid(
    level: SwingPoint,
    original_direction: MarketTrend,
    four_hour_bars: Iterable[Candlestick],
    *,
    as_of: datetime,
) -> RaidFact | None:
    """Classify the first wholly post-confirmation trade-through of a Daily level."""
    wanted = (
        SwingType.SWING_HIGH
        if original_direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    if level.timeframe != "1d" or level.swing_type is not wanted:
        return None
    bars = sorted(
        (
            bar for bar in four_hour_bars
            if bar.symbol == level.symbol
            and bar.timeframe == "4h"
            and bar.event_time >= level.confirmed_at
            and bar.available_at <= as_of
        ),
        key=lambda item: (item.available_at, item.event_time),
    )
    for bar in bars:
        traded_through = (
            bar.high > level.price
            if original_direction is MarketTrend.BULLISH
            else bar.low < level.price
        )
        if not traded_through:
            continue
        reclaimed = (
            bar.close < level.price
            if original_direction is MarketTrend.BULLISH
            else bar.close > level.price
        )
        if reclaimed:
            disposition = "RECLAIM"
        elif bar.close == level.price:
            disposition = "CLOSE_AT_LEVEL_AMBIGUOUS"
        else:
            disposition = "ACCEPTANCE"
        return RaidFact(
            level,
            original_direction,
            reversal_direction(original_direction),
            bar,
            disposition,
            bar.high if original_direction is MarketTrend.BULLISH else bar.low,
        )
    return None


def reversal_confirmation(
    raid: RaidFact,
    four_hour_bars: Sequence[Candlestick],
    four_hour_swings: Sequence[SwingPoint],
    daily_breaks: Iterable[StructureBreak],
    *,
    as_of: datetime,
) -> ReversalFact | None:
    """Find the first post-raid 4H close through a swing known at raid-bar open."""
    if raid.disposition != "RECLAIM":
        return None
    wanted = (
        SwingType.SWING_HIGH
        if raid.reversal_direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    anchors = [
        item for item in four_hour_swings
        if item.symbol == raid.level.symbol
        and item.timeframe == "4h"
        and item.swing_type is wanted
        and item.event_time < raid.candle.event_time
        and item.confirmed_at <= raid.candle.event_time
    ]
    if not anchors:
        return None
    anchor = max(
        anchors,
        key=lambda item: (item.bar_index, item.event_time, item.confirmed_at),
    )
    deadline = raid.candle.available_at + REVERSAL_WINDOW
    candidates = sorted(
        (
            bar for bar in four_hour_bars
            if bar.symbol == raid.level.symbol
            and bar.timeframe == "4h"
            and bar.event_time >= raid.candle.available_at
            and bar.available_at <= min(as_of, deadline)
        ),
        key=lambda item: (item.available_at, item.event_time),
    )
    for bar in candidates:
        if latest_daily_direction(
            daily_breaks, symbol=raid.level.symbol, as_of=bar.available_at
        ) is not raid.original_direction:
            return None
        if (
            raid.reversal_direction is MarketTrend.BEARISH
            and bar.high > raid.extreme
        ) or (
            raid.reversal_direction is MarketTrend.BULLISH
            and bar.low < raid.extreme
        ):
            return None
        confirmed = (
            bar.close > bar.open and bar.close > anchor.price
            if raid.reversal_direction is MarketTrend.BULLISH
            else bar.close < bar.open and bar.close < anchor.price
        )
        if confirmed:
            return ReversalFact(raid, anchor, bar)
    return None


def owned_h1_fvg(
    confirmation: ReversalFact,
    gaps: Iterable[FairValueGap],
) -> FairValueGap | None:
    """Return the first directional H1 FVG created inside the 4H break candle."""
    wanted = (
        FVGType.BULLISH
        if confirmation.raid.reversal_direction is MarketTrend.BULLISH
        else FVGType.BEARISH
    )
    eligible = sorted(
        (
            gap for gap in gaps
            if gap.symbol == confirmation.raid.level.symbol
            and gap.timeframe == "1h"
            and gap.fvg_type is wanted
            and confirmation.candle.event_time < gap.created_at
            and gap.created_at <= confirmation.candle.available_at
        ),
        key=lambda item: item.created_at,
    )
    return eligible[0] if eligible else None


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


def _result(lifecycle: str, reason: str, decision_at: datetime, **kwargs) -> EntryFact:
    return EntryFact(lifecycle, reason, decision_at, **kwargs)


def assess_h1_entry(
    confirmation: ReversalFact,
    gap: FairValueGap,
    h1_bars: Sequence[Candlestick],
    daily_swings: Iterable[SwingPoint],
    daily_breaks: Iterable[StructureBreak],
    *,
    as_of: datetime,
    adverse_slippage: float = 0.0002,
    minimum_live_rr: float = 1.5,
) -> EntryFact:
    """Assess the frozen H1 retrace/rejection route with explicit reasons."""
    start = confirmation.candle.available_at
    deadline = start + ENTRY_WINDOW
    observation_end = min(as_of, deadline)
    bars = sorted(
        (
            bar for bar in h1_bars
            if bar.symbol == gap.symbol
            and bar.timeframe == "1h"
            and bar.event_time >= start
            and bar.available_at <= observation_end
        ),
        key=lambda item: (item.event_time, item.available_at),
    )
    expected = start
    touch_at = None
    for bar in bars:
        if bar.event_time != expected:
            return _result("NO_TRADE", "DATA_UNAVAILABLE", bar.available_at, touch_at=touch_at)
        expected += ONE_HOUR
        if latest_daily_direction(
            daily_breaks, symbol=gap.symbol, as_of=bar.available_at
        ) is not confirmation.raid.original_direction:
            return _result("NO_TRADE", "DAILY_DIRECTION_CHANGED_BEFORE_ENTRY", bar.available_at, touch_at=touch_at)
        stop_breached = (
            bar.low < confirmation.raid.extreme
            if confirmation.raid.reversal_direction is MarketTrend.BULLISH
            else bar.high > confirmation.raid.extreme
        )
        if stop_breached:
            return _result("NO_TRADE", "RAID_EXTREME_INVALIDATED", bar.available_at, touch_at=touch_at)
        if not _touches(gap, bar):
            continue
        touch_at = touch_at or bar.available_at
        if _fully_mitigates(gap, bar):
            return _result("NO_TRADE", "H1_FVG_FULLY_MITIGATED", bar.available_at, touch_at=touch_at)
        if not _rejects(gap, bar):
            continue
        entry = bar.close
        stop = confirmation.raid.extreme
        wanted = (
            SwingType.SWING_HIGH
            if confirmation.raid.reversal_direction is MarketTrend.BULLISH
            else SwingType.SWING_LOW
        )
        destinations = [
            item for item in daily_swings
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
            return _result("NO_TRADE", "OPPOSING_DAILY_DESTINATION_UNAVAILABLE", bar.available_at, touch_at=touch_at, rejection_candle=bar)
        destination = (
            min(item.price for item in destinations)
            if wanted is SwingType.SWING_HIGH
            else max(item.price for item in destinations)
        )
        valid = (
            stop < entry < destination
            if confirmation.raid.reversal_direction is MarketTrend.BULLISH
            else destination < entry < stop
        )
        if not valid:
            return _result("NO_TRADE", "CONFIRMATION_GEOMETRY_INVALID", bar.available_at, touch_at=touch_at, rejection_candle=bar)
        raw_rr = abs(destination - entry) / abs(entry - stop)
        filled = (
            entry * (1 + adverse_slippage)
            if confirmation.raid.reversal_direction is MarketTrend.BULLISH
            else entry * (1 - adverse_slippage)
        )
        live_rr = abs(destination - filled) / abs(filled - stop)
        common = {
            "touch_at": touch_at,
            "rejection_candle": bar,
            "entry": entry,
            "invalidation": stop,
            "destination": destination,
            "raw_rr": raw_rr,
            "live_rr": live_rr,
        }
        if live_rr < minimum_live_rr:
            return _result("NO_TRADE", "INSUFFICIENT_NET_TARGET_ROOM", bar.available_at, **common)
        return _result("EXECUTABLE_REFERENCE", "ENTRY_CONFIRMED", bar.available_at, **common)

    if observation_end >= expected + ONE_HOUR:
        return _result("NO_TRADE", "DATA_UNAVAILABLE", observation_end, touch_at=touch_at)
    if as_of < deadline:
        return _result("WAIT", "PENDING_AFTER_TOUCH" if touch_at else "PENDING_UNTOUCHED", as_of, touch_at=touch_at)
    return _result("NO_TRADE", "TOUCHED_WITHOUT_REJECTION" if touch_at else "THESIS_EXPIRED", deadline, touch_at=touch_at)
