from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import Candlestick, FVGStatus, FVGType
from engine.imbalance import FVGDetector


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


def bullish_sequence() -> list[Candlestick]:
    return [
        candle(0, open_price=95.0, high=100.0, low=90.0, close=98.0),
        candle(1, open_price=101.0, high=104.0, low=99.0, close=102.0),
        candle(2, open_price=106.0, high=110.0, low=105.0, close=108.0),
    ]


def bearish_sequence() -> list[Candlestick]:
    return [
        candle(0, open_price=105.0, high=110.0, low=100.0, close=102.0),
        candle(1, open_price=99.0, high=101.0, low=97.0, close=98.0),
        candle(2, open_price=92.0, high=95.0, low=90.0, close=93.0),
    ]


def test_detects_bullish_fvg_with_correct_bounds() -> None:
    gaps = FVGDetector().detect_fvgs(bullish_sequence())

    assert len(gaps) == 1
    assert gaps[0].fvg_type is FVGType.BULLISH
    assert gaps[0].top_price == 105.0
    assert gaps[0].bottom_price == 100.0
    assert gaps[0].created_at == START + timedelta(hours=3)
    assert gaps[0].status is FVGStatus.UNMITIGATED


def test_detects_bearish_fvg_with_correct_bounds() -> None:
    gaps = FVGDetector().detect_fvgs(bearish_sequence())

    assert len(gaps) == 1
    assert gaps[0].fvg_type is FVGType.BEARISH
    assert gaps[0].top_price == 100.0
    assert gaps[0].bottom_price == 95.0


def test_bullish_fvg_partial_then_full_mitigation() -> None:
    partial = candle(
        3, open_price=108.0, high=109.0, low=103.0, close=106.0
    )
    full = candle(
        4, open_price=104.0, high=106.0, low=99.0, close=101.0
    )
    detector = FVGDetector()

    partial_state = detector.detect_fvgs([*bullish_sequence(), partial])[0]
    full_state = detector.detect_fvgs(
        [*bullish_sequence(), partial, full]
    )[0]

    assert partial_state.status is FVGStatus.PARTIALLY_MITIGATED
    assert partial_state.mitigated_at == partial.available_at
    assert full_state.status is FVGStatus.FULLY_MITIGATED
    assert full_state.mitigated_at == full.available_at


def test_bearish_fvg_partial_then_full_mitigation() -> None:
    partial = candle(
        3, open_price=94.0, high=97.0, low=91.0, close=96.0
    )
    full = candle(
        4, open_price=98.0, high=101.0, low=94.0, close=99.0
    )
    detector = FVGDetector()

    partial_state = detector.detect_fvgs([*bearish_sequence(), partial])[0]
    full_state = detector.detect_fvgs(
        [*bearish_sequence(), partial, full]
    )[0]

    assert partial_state.status is FVGStatus.PARTIALLY_MITIGATED
    assert partial_state.mitigated_at == partial.available_at
    assert full_state.status is FVGStatus.FULLY_MITIGATED
    assert full_state.mitigated_at == full.available_at


def test_as_of_prevents_future_fvg_and_mitigation_leakage() -> None:
    partial = candle(
        3, open_price=108.0, high=109.0, low=103.0, close=106.0
    )
    candles = [*bullish_sequence(), partial]
    detector = FVGDetector()

    before_bar_three_close = detector.detect_fvgs(
        candles, as_of=START + timedelta(hours=2)
    )
    at_bar_three_close = detector.detect_fvgs(
        candles, as_of=START + timedelta(hours=3)
    )
    after_partial_touch = detector.detect_fvgs(
        candles, as_of=START + timedelta(hours=4)
    )

    assert before_bar_three_close == []
    assert at_bar_three_close[0].status is FVGStatus.UNMITIGATED
    assert after_partial_touch[0].status is FVGStatus.PARTIALLY_MITIGATED


def test_fvg_is_immutable() -> None:
    gap = FVGDetector().detect_fvgs(bullish_sequence())[0]

    with pytest.raises(FrozenInstanceError):
        gap.status = FVGStatus.FULLY_MITIGATED  # type: ignore[misc]
