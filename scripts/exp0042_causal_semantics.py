"""Pure causal primitives for the EXP-0042 blind annotation pass.

The helpers in this module derive only facts that are available at the supplied
cutoff.  They deliberately do not read outcomes, choose parameters, or mutate
the running shadow engine.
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


CONFIRMATION_WINDOW = timedelta(hours=24)


@dataclass(frozen=True, slots=True)
class TouchFact:
    candle: Candlestick
    depth: str  # PARTIAL or FULL


@dataclass(frozen=True, slots=True)
class EntryFact:
    candle: Candlestick
    entry: float
    invalidation: float
    destination: float
    gross_rr: float
    lifecycle: str


def _direction(gap: FairValueGap) -> MarketTrend:
    return (
        MarketTrend.BULLISH
        if gap.fvg_type is FVGType.BULLISH
        else MarketTrend.BEARISH
    )


def owning_daily_break(
    gap: FairValueGap,
    daily_breaks: Iterable[StructureBreak],
) -> StructureBreak | None:
    """Bind a gap to the unique latest Daily structure break known at creation."""
    eligible = [
        item
        for item in daily_breaks
        if item.symbol == gap.symbol
        and item.timeframe == "1d"
        and item.confirmed_at <= gap.created_at
    ]
    if not eligible:
        return None
    latest_at = max(item.confirmed_at for item in eligible)
    latest = [item for item in eligible if item.confirmed_at == latest_at]
    if len(latest) != 1 or latest[0].direction is not _direction(gap):
        return None
    return latest[0]


def first_touch(
    gap: FairValueGap,
    four_hour_bars: Iterable[Candlestick],
    *,
    as_of: datetime,
) -> TouchFact | None:
    """Return the first wholly post-creation 4H bar that reaches the gap."""
    bars = sorted(
        (
            bar
            for bar in four_hour_bars
            if bar.symbol == gap.symbol
            and bar.timeframe == "4h"
            and bar.event_time >= gap.created_at
            and bar.available_at <= as_of
        ),
        key=lambda item: (item.available_at, item.event_time),
    )
    for bar in bars:
        if gap.fvg_type is FVGType.BULLISH and bar.low <= gap.top_price:
            return TouchFact(
                bar,
                "FULL" if bar.low <= gap.bottom_price else "PARTIAL",
            )
        if gap.fvg_type is FVGType.BEARISH and bar.high >= gap.bottom_price:
            return TouchFact(
                bar,
                "FULL" if bar.high >= gap.top_price else "PARTIAL",
            )
    return None


def daily_thesis_invalidated(
    gap: FairValueGap,
    owner: StructureBreak,
    daily_bars: Iterable[Candlestick],
    daily_breaks: Iterable[StructureBreak],
    *,
    as_of: datetime,
) -> bool:
    """Use only closed Daily facts available by ``as_of``."""
    direction = _direction(gap)
    if any(
        item.symbol == gap.symbol
        and item.timeframe == "1d"
        and item.confirmed_at > owner.confirmed_at
        and item.confirmed_at <= as_of
        and item.direction is not direction
        for item in daily_breaks
    ):
        return True
    for bar in daily_bars:
        if (
            bar.symbol != gap.symbol
            or bar.timeframe != "1d"
            or bar.event_time < gap.created_at
            or bar.available_at > as_of
        ):
            continue
        if direction is MarketTrend.BULLISH and bar.close <= gap.bottom_price:
            return True
        if direction is MarketTrend.BEARISH and bar.close >= gap.top_price:
            return True
    return False


def redisplacement_confirmation(
    gap: FairValueGap,
    touch: TouchFact,
    four_hour_bars: Sequence[Candlestick],
    four_hour_swings: Sequence[SwingPoint],
    *,
    as_of: datetime,
) -> Candlestick | None:
    """Find the first directional 4H close through a pre-bar confirmed swing."""
    if touch.depth != "PARTIAL":
        return None
    direction = _direction(gap)
    deadline = touch.candle.available_at + CONFIRMATION_WINDOW
    candidates = sorted(
        (
            bar
            for bar in four_hour_bars
            if bar.symbol == gap.symbol
            and bar.timeframe == "4h"
            and bar.event_time >= touch.candle.event_time
            and bar.available_at >= touch.candle.available_at
            and bar.available_at <= min(as_of, deadline)
        ),
        key=lambda item: (item.available_at, item.event_time),
    )
    wanted = (
        SwingType.SWING_HIGH
        if direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    for bar in candidates:
        # A distal-edge print before confirmation ends the first-rebalance thesis.
        if direction is MarketTrend.BULLISH and bar.low <= gap.bottom_price:
            return None
        if direction is MarketTrend.BEARISH and bar.high >= gap.top_price:
            return None
        known = [
            swing
            for swing in four_hour_swings
            if swing.symbol == gap.symbol
            and swing.timeframe == "4h"
            and swing.swing_type is wanted
            and swing.event_time >= gap.created_at
            and swing.confirmed_at <= bar.event_time
        ]
        if not known:
            continue
        latest = max(
            known,
            key=lambda item: (item.bar_index, item.event_time, item.confirmed_at),
        )
        if (
            direction is MarketTrend.BULLISH
            and bar.close > bar.open
            and bar.close > latest.price
        ):
            return bar
        if (
            direction is MarketTrend.BEARISH
            and bar.close < bar.open
            and bar.close < latest.price
        ):
            return bar
    return None


def structural_invalidation(
    gap: FairValueGap,
    touch: TouchFact,
    confirmation: Candlestick,
    four_hour_bars: Iterable[Candlestick],
) -> float:
    """Return the adverse-most known pullback/FVG boundary reference."""
    pullback = [
        bar
        for bar in four_hour_bars
        if bar.symbol == gap.symbol
        and bar.timeframe == "4h"
        and bar.event_time >= touch.candle.event_time
        and bar.available_at <= confirmation.available_at
    ]
    if not pullback:
        raise ValueError("pullback interval has no 4H bars")
    if gap.fvg_type is FVGType.BULLISH:
        return min(gap.bottom_price, *(bar.low for bar in pullback))
    return max(gap.top_price, *(bar.high for bar in pullback))


def next_h1_entry(
    gap: FairValueGap,
    confirmation: Candlestick,
    invalidation: float,
    daily_swings: Iterable[SwingPoint],
    h1_bars: Iterable[Candlestick],
    *,
    as_of: datetime,
) -> EntryFact | None:
    """Build the next-contiguous-H1-open reference and nearest known target."""
    matches = [
        bar
        for bar in h1_bars
        if bar.symbol == gap.symbol
        and bar.timeframe == "1h"
        and bar.event_time == confirmation.available_at
        and bar.available_at == confirmation.available_at + timedelta(hours=1)
        and bar.available_at <= as_of
    ]
    if len(matches) != 1:
        return None
    bar = matches[0]
    direction = _direction(gap)
    wanted = (
        SwingType.SWING_HIGH
        if direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    known = [
        swing
        for swing in daily_swings
        if swing.symbol == gap.symbol
        and swing.timeframe == "1d"
        and swing.swing_type is wanted
        and swing.confirmed_at <= confirmation.available_at
        and (
            (direction is MarketTrend.BULLISH and swing.price > bar.open)
            or (direction is MarketTrend.BEARISH and swing.price < bar.open)
        )
    ]
    if not known:
        return None
    destination = (
        min(item.price for item in known)
        if direction is MarketTrend.BULLISH
        else max(item.price for item in known)
    )
    entry = bar.open
    valid = (
        invalidation < entry < destination
        if direction is MarketTrend.BULLISH
        else destination < entry < invalidation
    )
    if not valid:
        return EntryFact(bar, entry, invalidation, destination, 0.0, "MISSED")
    risk = abs(entry - invalidation)
    reward = abs(destination - entry)
    return EntryFact(
        bar,
        entry,
        invalidation,
        destination,
        reward / risk,
        "EXECUTABLE_REFERENCE",
    )
