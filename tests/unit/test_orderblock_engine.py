from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    MarketTrend,
    OBStatus,
    OBType,
    StructureBreak,
    StructureBreakType,
    SwingPoint,
    SwingType,
)
from engine.imbalance import OrderBlockDetector


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


def candle(
    index: int,
    *,
    open_price: float,
    high: float,
    low: float,
    close: float,
) -> Candlestick:
    event_time = START + timedelta(hours=index)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=event_time,
        available_at=event_time + timedelta(hours=1),
        open=open_price,
        high=high,
        low=low,
        close=close,
        volume=100.0,
    )


def structure_break(
    breaking_candle: Candlestick,
    direction: MarketTrend,
    level: float,
) -> StructureBreak:
    swing_type = (
        SwingType.SWING_HIGH
        if direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    broken_swing = SwingPoint(
        symbol="BTCUSDT",
        timeframe="1h",
        swing_type=swing_type,
        price=level,
        event_time=START,
        confirmed_at=START + timedelta(hours=1),
        bar_index=0,
    )
    return StructureBreak(
        symbol="BTCUSDT",
        timeframe="1h",
        break_type=StructureBreakType.BOS,
        direction=direction,
        broken_swing=broken_swing,
        breaking_candle=breaking_candle,
        event_time=breaking_candle.event_time,
        confirmed_at=breaking_candle.available_at,
    )


def bullish_setup() -> tuple[list[Candlestick], StructureBreak]:
    candles = [
        candle(0, open_price=100.0, high=102.0, low=94.0, close=95.0),
        candle(1, open_price=95.0, high=104.0, low=95.0, close=103.0),
        candle(2, open_price=103.0, high=114.0, low=102.0, close=112.0),
    ]
    return candles, structure_break(candles[2], MarketTrend.BULLISH, 108.0)


def bearish_setup() -> tuple[list[Candlestick], StructureBreak]:
    candles = [
        candle(0, open_price=95.0, high=102.0, low=94.0, close=100.0),
        candle(1, open_price=100.0, high=100.0, low=96.0, close=97.0),
        candle(2, open_price=97.0, high=98.0, low=86.0, close=88.0),
    ]
    return candles, structure_break(candles[2], MarketTrend.BEARISH, 92.0)


def test_detects_bullish_order_block_from_last_bearish_candle() -> None:
    candles, event = bullish_setup()

    blocks = OrderBlockDetector().detect_order_blocks(candles, [event])

    assert len(blocks) == 1
    assert blocks[0].ob_type is OBType.BULLISH
    assert blocks[0].candle is candles[0]
    assert blocks[0].high_price == 102.0
    assert blocks[0].low_price == 94.0
    assert blocks[0].created_at == event.confirmed_at
    assert blocks[0].status is OBStatus.ACTIVE


def test_detects_bearish_order_block_from_last_bullish_candle() -> None:
    candles, event = bearish_setup()

    blocks = OrderBlockDetector().detect_order_blocks(candles, [event])

    assert len(blocks) == 1
    assert blocks[0].ob_type is OBType.BEARISH
    assert blocks[0].candle is candles[0]
    assert blocks[0].created_at == event.confirmed_at


def test_order_block_does_not_exist_before_break_confirmation() -> None:
    candles, event = bullish_setup()
    detector = OrderBlockDetector()

    before = detector.detect_order_blocks(
        candles, [event], as_of=START + timedelta(hours=2)
    )
    at_confirmation = detector.detect_order_blocks(
        candles, [event], as_of=START + timedelta(hours=3)
    )

    assert before == []
    assert at_confirmation[0].created_at == event.confirmed_at


def test_order_block_mitigation_and_invalidation_are_close_timed() -> None:
    candles, event = bullish_setup()
    mitigation = candle(
        3, open_price=108.0, high=110.0, low=100.0, close=105.0
    )
    invalidation = candle(
        3, open_price=100.0, high=101.0, low=92.0, close=93.0
    )
    detector = OrderBlockDetector()

    mitigated = detector.detect_order_blocks(
        [*candles, mitigation], [event]
    )[0]
    invalidated = detector.detect_order_blocks(
        [*candles, invalidation], [event]
    )[0]

    assert mitigated.status is OBStatus.MITIGATED
    assert mitigated.resolved_at == mitigation.available_at
    assert invalidated.status is OBStatus.INVALIDATED
    assert invalidated.resolved_at == invalidation.available_at


def test_as_of_prevents_future_lifecycle_state_leakage() -> None:
    candles, event = bullish_setup()
    mitigation = candle(
        3, open_price=108.0, high=110.0, low=100.0, close=105.0
    )
    detector = OrderBlockDetector()

    active = detector.detect_order_blocks(
        [*candles, mitigation],
        [event],
        as_of=START + timedelta(hours=3),
    )[0]
    resolved = detector.detect_order_blocks(
        [*candles, mitigation],
        [event],
        as_of=START + timedelta(hours=4),
    )[0]

    assert active.status is OBStatus.ACTIVE
    assert active.resolved_at is None
    assert resolved.status is OBStatus.MITIGATED
    assert resolved.resolved_at == mitigation.available_at


def test_order_block_is_immutable() -> None:
    candles, event = bullish_setup()
    block = OrderBlockDetector().detect_order_blocks(candles, [event])[0]

    with pytest.raises(FrozenInstanceError):
        block.status = OBStatus.INVALIDATED  # type: ignore[misc]
