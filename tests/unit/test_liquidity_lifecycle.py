from datetime import datetime, timedelta, timezone

from core.domain import (
    Candlestick,
    LiquidityPool,
    LiquidityType,
    PoolStatus,
    SwingPoint,
    SwingType,
)
from engine.liquidity import LiquidityLifecycleManager


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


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


def pool(pool_type: LiquidityType) -> LiquidityPool:
    swing_type = (
        SwingType.SWING_HIGH
        if pool_type is LiquidityType.EQH
        else SwingType.SWING_LOW
    )
    points = (
        swing(swing_type, 100.0, 0, 2),
        swing(swing_type, 100.0, 2, 4),
    )
    return LiquidityPool(
        symbol="BTCUSDT",
        timeframe="1h",
        pool_type=pool_type,
        level_price=100.0,
        swing_points=points,
        created_at=START + timedelta(hours=4),
    )


def candle(
    hour: int, *, high: float, low: float, close: float
) -> Candlestick:
    event_time = START + timedelta(hours=hour)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=event_time,
        available_at=event_time + timedelta(hours=1),
        open=close,
        high=high,
        low=low,
        close=close,
        volume=100.0,
    )


def test_active_pool_transitions_to_swept_on_wick_raid() -> None:
    active = pool(LiquidityType.EQH)
    raid = candle(4, high=101.0, low=99.0, close=100.0)

    resolved = LiquidityLifecycleManager().update_pool_states(
        [active], [raid]
    )[0]

    assert resolved.status is PoolStatus.SWEPT
    assert resolved.resolved_at == raid.available_at
    assert resolved.is_swept
    assert active.status is PoolStatus.ACTIVE
    assert active.resolved_at is None


def test_active_pool_transitions_to_invalidated_on_body_break() -> None:
    active = pool(LiquidityType.EQL)
    breakout = candle(4, high=101.0, low=98.0, close=99.0)

    resolved = LiquidityLifecycleManager().update_pool_states(
        [active], [breakout]
    )[0]

    assert resolved.status is PoolStatus.INVALIDATED
    assert resolved.resolved_at == breakout.available_at
    assert not resolved.is_swept


def test_as_of_does_not_expose_future_resolution() -> None:
    active = pool(LiquidityType.EQH)
    future_raid = candle(5, high=101.0, low=99.0, close=100.0)
    manager = LiquidityLifecycleManager()

    before = manager.update_pool_states(
        [active],
        [future_raid],
        as_of=START + timedelta(hours=5),
    )[0]
    after = manager.update_pool_states(
        [active],
        [future_raid],
        as_of=START + timedelta(hours=6),
    )[0]

    assert before.status is PoolStatus.ACTIVE
    assert before.resolved_at is None
    assert after.status is PoolStatus.SWEPT
    assert after.resolved_at == future_raid.available_at


def test_resolved_pool_projects_back_to_active_before_resolution() -> None:
    active = pool(LiquidityType.EQH)
    raid = candle(5, high=101.0, low=99.0, close=100.0)
    manager = LiquidityLifecycleManager()
    resolved = manager.update_pool_states([active], [raid])[0]

    historical = manager.update_pool_states(
        [resolved],
        [raid],
        as_of=START + timedelta(hours=5),
    )[0]

    assert historical.status is PoolStatus.ACTIVE
    assert historical.resolved_at is None
