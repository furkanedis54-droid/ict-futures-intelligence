from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    MarketTrend,
    StructureBreakType,
    SwingPoint,
    SwingType,
)
from engine.structure import StructureBreakDetector


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


def candle(index: int, close: float) -> Candlestick:
    event_time = START + timedelta(hours=index)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=event_time,
        available_at=event_time + timedelta(hours=1),
        open=close,
        high=close + 2.0,
        low=close - 2.0,
        close=close,
        volume=100.0,
    )


def swing(
    swing_type: SwingType,
    price: float,
    bar_index: int,
    confirmed_hour: int,
) -> SwingPoint:
    return SwingPoint(
        symbol="BTCUSDT",
        timeframe="1h",
        swing_type=swing_type,
        price=price,
        event_time=START + timedelta(hours=bar_index),
        confirmed_at=START + timedelta(hours=confirmed_hour),
        bar_index=bar_index,
    )


def test_detects_bullish_bos() -> None:
    candles = [candle(0, 100.0), candle(1, 106.0), candle(2, 104.0), candle(3, 116.0)]
    swings = [
        swing(SwingType.SWING_HIGH, 105.0, 0, 1),
        swing(SwingType.SWING_HIGH, 110.0, 2, 3),
    ]

    breaks = StructureBreakDetector().detect_breaks(candles, swings)

    assert [(item.break_type, item.direction) for item in breaks] == [
        (StructureBreakType.BOS, MarketTrend.BULLISH),
        (StructureBreakType.BOS, MarketTrend.BULLISH),
    ]
    assert breaks[-1].broken_swing is swings[-1]


def test_detects_bearish_bos() -> None:
    candles = [candle(0, 100.0), candle(1, 94.0), candle(2, 96.0), candle(3, 84.0)]
    swings = [
        swing(SwingType.SWING_LOW, 95.0, 0, 1),
        swing(SwingType.SWING_LOW, 90.0, 2, 3),
    ]

    breaks = StructureBreakDetector().detect_breaks(candles, swings)

    assert [(item.break_type, item.direction) for item in breaks] == [
        (StructureBreakType.BOS, MarketTrend.BEARISH),
        (StructureBreakType.BOS, MarketTrend.BEARISH),
    ]


def test_detects_bearish_mss_after_bullish_trend() -> None:
    candles = [candle(0, 100.0), candle(1, 106.0), candle(2, 104.0), candle(3, 93.0)]
    swings = [
        swing(SwingType.SWING_HIGH, 105.0, 0, 1),
        swing(SwingType.SWING_LOW, 95.0, 2, 3),
    ]

    breaks = StructureBreakDetector().detect_breaks(candles, swings)

    assert breaks[-1].break_type is StructureBreakType.MSS
    assert breaks[-1].direction is MarketTrend.BEARISH
    assert breaks[-1].confirmed_at == candles[-1].available_at


def test_detects_bullish_mss_after_bearish_trend() -> None:
    candles = [candle(0, 100.0), candle(1, 94.0), candle(2, 96.0), candle(3, 107.0)]
    swings = [
        swing(SwingType.SWING_LOW, 95.0, 0, 1),
        swing(SwingType.SWING_HIGH, 105.0, 2, 3),
    ]

    breaks = StructureBreakDetector().detect_breaks(candles, swings)

    assert breaks[-1].break_type is StructureBreakType.MSS
    assert breaks[-1].direction is MarketTrend.BULLISH


def test_unconfirmed_swing_cannot_trigger_break() -> None:
    candles = [candle(0, 100.0), candle(1, 110.0)]
    future_swing = swing(SwingType.SWING_HIGH, 105.0, 0, 3)

    breaks = StructureBreakDetector().detect_breaks(candles, [future_swing])

    assert breaks == []


def test_late_data_cannot_retroactively_break_a_future_swing() -> None:
    delayed_candle = Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=START,
        available_at=START + timedelta(hours=10),
        open=110.0,
        high=112.0,
        low=108.0,
        close=110.0,
        volume=100.0,
    )
    later_swing = swing(SwingType.SWING_HIGH, 105.0, 5, 7)

    breaks = StructureBreakDetector().detect_breaks(
        [delayed_candle], [later_swing]
    )

    assert breaks == []


def test_structure_break_is_immutable() -> None:
    detected = StructureBreakDetector().detect_breaks(
        [candle(0, 100.0), candle(1, 106.0)],
        [swing(SwingType.SWING_HIGH, 105.0, 0, 1)],
    )[0]

    with pytest.raises(FrozenInstanceError):
        detected.direction = MarketTrend.BEARISH  # type: ignore[misc]


def test_overlap_resolution_uses_closed_candle_direction_when_enabled() -> None:
    candles = [
        candle(0, 100.0),
        Candlestick(
            symbol="BTCUSDT", timeframe="1h",
            event_time=START + timedelta(hours=1),
            available_at=START + timedelta(hours=2),
            open=90.0, high=110.0, low=80.0, close=100.0, volume=100.0,
        ),
    ]
    swings = [
        swing(SwingType.SWING_HIGH, 95.0, 0, 1),
        swing(SwingType.SWING_LOW, 105.0, 0, 1),
    ]

    breaks = StructureBreakDetector().detect_breaks(
        candles, swings, resolve_overlaps=True
    )

    assert len(breaks) == 1
    assert breaks[0].direction is MarketTrend.BULLISH
