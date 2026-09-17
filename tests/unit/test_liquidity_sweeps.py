from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    LiquidityPool,
    LiquidityType,
    SweepType,
    SwingPoint,
    SwingType,
)
from engine.liquidity import LiquiditySweepDetector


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


def pool(pool_type: LiquidityType, *points: SwingPoint) -> LiquidityPool:
    return LiquidityPool(
        symbol="BTCUSDT",
        timeframe="1h",
        pool_type=pool_type,
        level_price=sum(point.price for point in points) / len(points),
        swing_points=tuple(points),
        created_at=max(point.confirmed_at for point in points),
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


def test_detects_bsl_sweep_above_eqh_with_close_below() -> None:
    first = swing(SwingType.SWING_HIGH, 100.0, 0, 2)
    second = swing(SwingType.SWING_HIGH, 100.1, 2, 4)
    eqh = pool(LiquidityType.EQH, first, second)
    sweeping_candle = candle(4, high=101.0, low=99.0, close=100.0)

    sweeps = LiquiditySweepDetector().detect_sweeps(
        [sweeping_candle], [eqh], [first, second]
    )

    assert len(sweeps) == 1
    assert sweeps[0].sweep_type is SweepType.BSL_SWEEP
    assert sweeps[0].associated_pool is eqh
    assert sweeps[0].associated_swing is None
    assert sweeps[0].confirmed_at == sweeping_candle.available_at


def test_detects_ssl_sweep_below_swing_low_with_close_above() -> None:
    low = swing(SwingType.SWING_LOW, 90.0, 0, 2)
    sweeping_candle = candle(2, high=91.0, low=89.0, close=90.5)

    sweeps = LiquiditySweepDetector().detect_sweeps(
        [sweeping_candle], [], [low]
    )

    assert len(sweeps) == 1
    assert sweeps[0].sweep_type is SweepType.SSL_SWEEP
    assert sweeps[0].associated_swing is low
    assert sweeps[0].confirmed_at == sweeping_candle.available_at


@pytest.mark.parametrize(
    "target,candidate",
    [
        (
            swing(SwingType.SWING_HIGH, 100.0, 0, 2),
            candle(2, high=102.0, low=99.0, close=101.0),
        ),
        (
            swing(SwingType.SWING_LOW, 90.0, 0, 2),
            candle(2, high=91.0, low=88.0, close=89.0),
        ),
    ],
)
def test_body_breakout_does_not_trigger_sweep(
    target: SwingPoint, candidate: Candlestick
) -> None:
    assert LiquiditySweepDetector().detect_sweeps(
        [candidate], [], [target]
    ) == []


def test_future_pool_cannot_be_swept_by_past_candle() -> None:
    first = swing(SwingType.SWING_HIGH, 100.0, 0, 2)
    future = swing(SwingType.SWING_HIGH, 100.1, 4, 6)
    future_pool = pool(LiquidityType.EQH, first, future)
    past_candle = candle(3, high=101.0, low=99.0, close=100.0)

    sweeps = LiquiditySweepDetector().detect_sweeps(
        [past_candle], [future_pool], []
    )

    assert sweeps == []


def test_liquidity_sweep_is_immutable() -> None:
    target = swing(SwingType.SWING_HIGH, 100.0, 0, 2)
    detected = LiquiditySweepDetector().detect_sweeps(
        [candle(2, high=101.0, low=99.0, close=100.0)],
        [],
        [target],
    )[0]

    with pytest.raises(FrozenInstanceError):
        detected.confirmed_at = START  # type: ignore[misc]
