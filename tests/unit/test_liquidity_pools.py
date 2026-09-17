from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import LiquidityType, SwingPoint, SwingType
from engine.liquidity import LiquidityPoolDetector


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


def test_detects_eqh_and_eql_inside_tolerance() -> None:
    high_one = swing(SwingType.SWING_HIGH, 100.0, 0, 2)
    high_two = swing(SwingType.SWING_HIGH, 100.05, 2, 4)
    low_one = swing(SwingType.SWING_LOW, 90.0, 1, 3)
    low_two = swing(SwingType.SWING_LOW, 89.95, 3, 5)

    pools = LiquidityPoolDetector().detect_pools(
        [high_one, high_two, low_one, low_two]
    )

    assert [pool.pool_type for pool in pools] == [
        LiquidityType.EQH,
        LiquidityType.EQL,
    ]
    assert pools[0].swing_points == (high_one, high_two)
    assert pools[0].level_price == pytest.approx(100.025)
    assert pools[0].created_at == high_two.confirmed_at
    assert pools[1].swing_points == (low_one, low_two)
    assert not pools[0].is_swept


def test_swings_outside_tolerance_do_not_form_pool() -> None:
    swings = [
        swing(SwingType.SWING_HIGH, 100.0, 0, 2),
        swing(SwingType.SWING_HIGH, 100.2, 2, 4),
        swing(SwingType.SWING_LOW, 90.0, 1, 3),
        swing(SwingType.SWING_LOW, 89.8, 3, 5),
    ]

    assert LiquidityPoolDetector().detect_pools(swings) == []


def test_as_of_excludes_future_confirmed_swing() -> None:
    first = swing(SwingType.SWING_HIGH, 100.0, 0, 2)
    future = swing(SwingType.SWING_HIGH, 100.05, 2, 5)
    detector = LiquidityPoolDetector()

    before_confirmation = detector.detect_pools(
        [first, future], as_of=START + timedelta(hours=4)
    )
    at_confirmation = detector.detect_pools(
        [first, future], as_of=START + timedelta(hours=5)
    )

    assert before_confirmation == []
    assert len(at_confirmation) == 1
    assert at_confirmation[0].created_at == future.confirmed_at


def test_liquidity_pool_and_swing_collection_are_immutable() -> None:
    pool = LiquidityPoolDetector().detect_pools(
        [
            swing(SwingType.SWING_LOW, 90.0, 0, 2),
            swing(SwingType.SWING_LOW, 90.05, 2, 4),
        ]
    )[0]

    with pytest.raises(FrozenInstanceError):
        pool.is_swept = True  # type: ignore[misc]
    with pytest.raises(AttributeError):
        pool.swing_points.append(pool.swing_points[0])  # type: ignore[attr-defined]


def test_cluster_uses_full_price_span_not_chained_pair_distance() -> None:
    swings = [
        swing(SwingType.SWING_HIGH, 100.0, 0, 2),
        swing(SwingType.SWING_HIGH, 100.09, 2, 4),
        swing(SwingType.SWING_HIGH, 100.18, 4, 6),
    ]

    pools = LiquidityPoolDetector().detect_pools(swings)

    assert len(pools) == 1
    assert pools[0].swing_points == (swings[0], swings[1])
