from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import Candlestick, SwingType
from engine.structure import SwingDetector


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


def candle(index: int, high: float, low: float) -> Candlestick:
    event_time = START + timedelta(hours=index)
    middle = (high + low) / 2
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=event_time,
        available_at=event_time + timedelta(hours=1),
        open=middle,
        high=high,
        low=low,
        close=middle,
        volume=100.0 + index,
    )


def structure_candles() -> list[Candlestick]:
    highs = [10.0, 12.0, 20.0, 13.0, 11.0, 12.0, 10.0]
    lows = [5.0, 6.0, 7.0, 6.0, 2.0, 5.0, 4.0]
    return [
        candle(index, high, low)
        for index, (high, low) in enumerate(zip(highs, lows))
    ]


def test_detects_expected_swing_high_and_swing_low() -> None:
    swings = SwingDetector().detect_swings(structure_candles())

    assert [swing.swing_type for swing in swings] == [
        SwingType.SWING_HIGH,
        SwingType.SWING_LOW,
    ]
    assert [(swing.bar_index, swing.price) for swing in swings] == [
        (2, 20.0),
        (4, 2.0),
    ]


def test_confirmation_waits_for_last_right_bar_to_close() -> None:
    candles = structure_candles()
    swings = SwingDetector().detect_swings(candles)

    high, low = swings
    assert high.confirmed_at == candles[4].available_at
    assert low.confirmed_at == candles[6].available_at
    assert all(swing.confirmed_at > swing.event_time for swing in swings)


def test_insufficient_data_returns_empty_list() -> None:
    candles = structure_candles()[:4]

    assert SwingDetector(left_bars=2, right_bars=2).detect_swings(candles) == []


def test_swing_point_is_immutable() -> None:
    swing = SwingDetector().detect_swings(structure_candles())[0]

    with pytest.raises(FrozenInstanceError):
        swing.price = 1.0  # type: ignore[misc]


def test_equal_neighbor_is_not_a_strict_swing() -> None:
    candles = structure_candles()
    candles[1] = candle(1, high=20.0, low=6.0)

    swings = SwingDetector().detect_swings(candles)

    assert all(swing.bar_index != 2 for swing in swings)
