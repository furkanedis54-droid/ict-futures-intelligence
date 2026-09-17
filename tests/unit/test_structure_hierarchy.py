from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    MarketTrend,
    StructureBreak,
    StructureBreakType,
    SwingPoint,
    SwingType,
)
from engine.structure import StructureHierarchyEngine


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


def hierarchy_swings() -> list[SwingPoint]:
    return [
        swing(SwingType.SWING_HIGH, 110.0, 0, 2),
        swing(SwingType.SWING_LOW, 90.0, 1, 3),
        swing(SwingType.SWING_HIGH, 105.0, 2, 4),
        swing(SwingType.SWING_LOW, 95.0, 3, 5),
        swing(SwingType.SWING_HIGH, 115.0, 4, 6),
        swing(SwingType.SWING_LOW, 85.0, 5, 7),
    ]


def break_swing(broken_swing: SwingPoint) -> StructureBreak:
    event_time = START + timedelta(hours=8)
    candle = Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=event_time,
        available_at=event_time + timedelta(hours=1),
        open=106.0,
        high=108.0,
        low=104.0,
        close=106.0,
        volume=100.0,
    )
    return StructureBreak(
        symbol="BTCUSDT",
        timeframe="1h",
        break_type=StructureBreakType.BOS,
        direction=MarketTrend.BULLISH,
        broken_swing=broken_swing,
        breaking_candle=candle,
        event_time=candle.event_time,
        confirmed_at=candle.available_at,
    )


def test_classifies_internal_and_external_swings_deterministically() -> None:
    swings = hierarchy_swings()
    broken_internal_high = break_swing(swings[2])

    external, internal = StructureHierarchyEngine().classify_structure(
        swings, [broken_internal_high]
    )

    assert external == [swings[0], swings[1], swings[2], swings[4], swings[5]]
    assert internal == [swings[3]]


def test_future_break_does_not_reclassify_historical_structure() -> None:
    swings = hierarchy_swings()
    future_break = break_swing(swings[2])

    external, internal = StructureHierarchyEngine().classify_structure(
        swings,
        [future_break],
        as_of=START + timedelta(hours=8),
    )

    assert swings[2] in internal
    assert swings[2] not in external


def test_current_dealing_range_and_equilibrium() -> None:
    engine = StructureHierarchyEngine()
    swings = hierarchy_swings()
    external, _ = engine.classify_structure(swings, [])

    dealing_range = engine.get_current_dealing_range(external)

    assert dealing_range is not None
    assert dealing_range.high_swing is swings[4]
    assert dealing_range.low_swing is swings[5]
    assert dealing_range.equilibrium_price == 100.0
    assert dealing_range.event_time == swings[5].event_time
    assert dealing_range.confirmed_at == swings[5].confirmed_at


def test_unconfirmed_external_swing_cannot_form_dealing_range() -> None:
    confirmed_high = swing(SwingType.SWING_HIGH, 110.0, 0, 2)
    future_low = swing(SwingType.SWING_LOW, 90.0, 1, 8)

    dealing_range = StructureHierarchyEngine().get_current_dealing_range(
        [confirmed_high, future_low],
        as_of=START + timedelta(hours=5),
    )

    assert dealing_range is None


def test_dealing_range_is_immutable() -> None:
    engine = StructureHierarchyEngine()
    external, _ = engine.classify_structure(hierarchy_swings(), [])
    dealing_range = engine.get_current_dealing_range(external)
    assert dealing_range is not None

    with pytest.raises(FrozenInstanceError):
        dealing_range.equilibrium_price = 0.0  # type: ignore[misc]
