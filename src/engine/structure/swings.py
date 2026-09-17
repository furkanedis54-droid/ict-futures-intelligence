"""Causal, non-repainting swing high and swing low detection."""

from typing import List

from core.domain import Candlestick, SwingPoint, SwingType
from data.validation import DataValidator


class SwingDetector:
    """Confirm strict local extrema after all right-side bars are closed."""

    def __init__(self, left_bars: int = 2, right_bars: int = 2) -> None:
        if (
            not isinstance(left_bars, int)
            or isinstance(left_bars, bool)
            or left_bars < 1
        ):
            raise ValueError("left_bars must be a positive integer")
        if (
            not isinstance(right_bars, int)
            or isinstance(right_bars, bool)
            or right_bars < 1
        ):
            raise ValueError("right_bars must be a positive integer")
        self._left_bars = left_bars
        self._right_bars = right_bars

    def detect_swings(self, candles: List[Candlestick]) -> List[SwingPoint]:
        required_count = self._left_bars + self._right_bars + 1
        if len(candles) < required_count:
            return []

        validation = DataValidator().validate_candlesticks(candles)
        if not validation.is_valid:
            raise ValueError(f"invalid candle stream: {validation.error_type}")
        if any(
            current.available_at < previous.available_at
            for previous, current in zip(candles, candles[1:])
        ):
            raise ValueError("candle availability times must be chronological")

        swings: List[SwingPoint] = []
        stop = len(candles) - self._right_bars
        for index in range(self._left_bars, stop):
            candidate = candles[index]
            left = candles[index - self._left_bars : index]
            right = candles[index + 1 : index + self._right_bars + 1]
            confirmed_at = right[-1].available_at

            if all(candidate.high > candle.high for candle in (*left, *right)):
                swings.append(
                    SwingPoint(
                        symbol=candidate.symbol,
                        timeframe=candidate.timeframe,
                        swing_type=SwingType.SWING_HIGH,
                        price=candidate.high,
                        event_time=candidate.event_time,
                        confirmed_at=confirmed_at,
                        bar_index=index,
                    )
                )

            if all(candidate.low < candle.low for candle in (*left, *right)):
                swings.append(
                    SwingPoint(
                        symbol=candidate.symbol,
                        timeframe=candidate.timeframe,
                        swing_type=SwingType.SWING_LOW,
                        price=candidate.low,
                        event_time=candidate.event_time,
                        confirmed_at=confirmed_at,
                        bar_index=index,
                    )
                )

        return swings
