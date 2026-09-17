from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    BreakerStatus,
    BreakerType,
    Candlestick,
    MarketTrend,
    OBStatus,
    OBType,
    OrderBlock,
    StructureBreak,
    StructureBreakType,
    SwingPoint,
    SwingType,
)
from engine.imbalance import BreakerBlockDetector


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
    return StructureBreak(
        symbol="BTCUSDT",
        timeframe="1h",
        break_type=StructureBreakType.BOS,
        direction=direction,
        broken_swing=SwingPoint(
            symbol="BTCUSDT",
            timeframe="1h",
            swing_type=swing_type,
            price=level,
            event_time=START,
            confirmed_at=START + timedelta(hours=1),
            bar_index=0,
        ),
        breaking_candle=breaking_candle,
        event_time=breaking_candle.event_time,
        confirmed_at=breaking_candle.available_at,
    )


def bullish_breaker_setup(
    *, include_mitigation: bool = False
) -> tuple[list[Candlestick], OrderBlock, StructureBreak]:
    candles = [
        candle(0, open_price=100.0, high=106.0, low=99.0, close=105.0),
        candle(1, open_price=105.0, high=106.0, low=96.0, close=98.0),
        candle(2, open_price=98.0, high=99.0, low=89.0, close=90.0),
        candle(3, open_price=90.0, high=104.0, low=89.0, close=103.0),
        candle(4, open_price=103.0, high=112.0, low=102.0, close=110.0),
    ]
    trigger = structure_break(candles[2], MarketTrend.BEARISH, 95.0)
    invalidating_break = structure_break(
        candles[4], MarketTrend.BULLISH, 108.0
    )
    order_block = OrderBlock(
        symbol="BTCUSDT",
        timeframe="1h",
        ob_type=OBType.BEARISH,
        high_price=candles[0].high,
        low_price=candles[0].low,
        candle=candles[0],
        triggering_break=trigger,
        created_at=trigger.confirmed_at,
        status=OBStatus.INVALIDATED,
        resolved_at=invalidating_break.confirmed_at,
    )
    if include_mitigation:
        candles.append(
            candle(5, open_price=110.0, high=112.0, low=104.0, close=109.0)
        )
    return candles, order_block, invalidating_break


def bearish_breaker_setup() -> tuple[list[Candlestick], OrderBlock, StructureBreak]:
    candles = [
        candle(0, open_price=105.0, high=106.0, low=99.0, close=100.0),
        candle(1, open_price=100.0, high=108.0, low=99.0, close=107.0),
        candle(2, open_price=107.0, high=112.0, low=106.0, close=110.0),
        candle(3, open_price=110.0, high=111.0, low=100.0, close=101.0),
        candle(4, open_price=101.0, high=102.0, low=93.0, close=95.0),
    ]
    trigger = structure_break(candles[2], MarketTrend.BULLISH, 108.0)
    invalidating_break = structure_break(
        candles[4], MarketTrend.BEARISH, 97.0
    )
    order_block = OrderBlock(
        symbol="BTCUSDT",
        timeframe="1h",
        ob_type=OBType.BULLISH,
        high_price=candles[0].high,
        low_price=candles[0].low,
        candle=candles[0],
        triggering_break=trigger,
        created_at=trigger.confirmed_at,
        status=OBStatus.INVALIDATED,
        resolved_at=invalidating_break.confirmed_at,
    )
    return candles, order_block, invalidating_break


def test_detects_bullish_breaker_from_invalidated_bearish_ob() -> None:
    candles, order_block, invalidating_break = bullish_breaker_setup()

    breakers = BreakerBlockDetector().detect_breaker_blocks(
        [order_block], [invalidating_break], candles
    )

    assert len(breakers) == 1
    assert breakers[0].breaker_type is BreakerType.BULLISH
    assert breakers[0].original_ob is order_block
    assert breakers[0].invalidating_break is invalidating_break
    assert breakers[0].created_at == invalidating_break.confirmed_at
    assert breakers[0].status is BreakerStatus.ACTIVE


def test_detects_bearish_breaker_from_invalidated_bullish_ob() -> None:
    candles, order_block, invalidating_break = bearish_breaker_setup()

    breaker = BreakerBlockDetector().detect_breaker_blocks(
        [order_block], [invalidating_break], candles
    )[0]

    assert breaker.breaker_type is BreakerType.BEARISH
    assert breaker.high_price == order_block.high_price
    assert breaker.low_price == order_block.low_price


def test_breaker_mitigation_is_confirmed_on_later_bar_close() -> None:
    candles, order_block, invalidating_break = bullish_breaker_setup(
        include_mitigation=True
    )

    breaker = BreakerBlockDetector().detect_breaker_blocks(
        [order_block], [invalidating_break], candles
    )[0]

    assert breaker.status is BreakerStatus.MITIGATED
    assert breaker.resolved_at == candles[-1].available_at
    assert breaker.resolved_at > breaker.created_at


def test_as_of_prevents_future_creation_and_mitigation_leakage() -> None:
    candles, order_block, invalidating_break = bullish_breaker_setup(
        include_mitigation=True
    )
    detector = BreakerBlockDetector()

    before_creation = detector.detect_breaker_blocks(
        [order_block],
        [invalidating_break],
        candles,
        as_of=START + timedelta(hours=4),
    )
    at_creation = detector.detect_breaker_blocks(
        [order_block],
        [invalidating_break],
        candles,
        as_of=START + timedelta(hours=5),
    )[0]
    after_mitigation = detector.detect_breaker_blocks(
        [order_block],
        [invalidating_break],
        candles,
        as_of=START + timedelta(hours=6),
    )[0]

    assert before_creation == []
    assert at_creation.status is BreakerStatus.ACTIVE
    assert at_creation.resolved_at is None
    assert after_mitigation.status is BreakerStatus.MITIGATED
    assert after_mitigation.resolved_at == candles[-1].available_at


def test_breaker_is_immutable() -> None:
    candles, order_block, invalidating_break = bullish_breaker_setup()
    breaker = BreakerBlockDetector().detect_breaker_blocks(
        [order_block], [invalidating_break], candles
    )[0]

    with pytest.raises(FrozenInstanceError):
        breaker.status = BreakerStatus.MITIGATED  # type: ignore[misc]
