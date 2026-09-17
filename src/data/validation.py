"""Deterministic checks on a single instrument/timeframe candle stream."""

from datetime import timedelta
from math import isfinite
import re
from typing import List

from core.domain import Candlestick, DataValidationResult


class DataValidator:
    """Validate without sorting, repairing, or mutating input.

    Fixed-duration timeframes use positive integers with s/m/h/d/w suffixes.
    Empty streams fail closed. Single candles pass temporal spacing checks.
    The first error is returned; per-candle integrity precedes stream ordering,
    and ordering precedes spacing so a reversed stream is never called a gap.
    """

    def validate_candlesticks(
        self, candles: List[Candlestick]
    ) -> DataValidationResult:
        if not candles:
            return DataValidationResult(False, "EMPTY_DATA")

        first = candles[0]
        match = re.fullmatch(r"([1-9][0-9]*)([smhdw])", first.timeframe)
        if match is None:
            return DataValidationResult(
                False, "INVALID_TIMEFRAME", {"timeframe": first.timeframe}
            )
        seconds = int(match[1]) * {"s": 1, "m": 60, "h": 3600,
                                  "d": 86400, "w": 604800}[match[2]]
        try:
            expected = timedelta(seconds=seconds)
        except OverflowError:
            return DataValidationResult(False, "INVALID_TIMEFRAME")

        for index, candle in enumerate(candles):
            if candle.symbol != first.symbol or candle.timeframe != first.timeframe:
                return DataValidationResult(False, "MIXED_STREAM", {"index": index})
            if candle.available_at < candle.event_time:
                return DataValidationResult(
                    False, "FUTURE_LEAK_RISK", {"index": index}
                )
            prices = (candle.open, candle.high, candle.low, candle.close)
            if (
                any(not isfinite(price) or price <= 0 for price in prices)
                or candle.high < max(candle.low, candle.open, candle.close)
                or candle.low > min(candle.open, candle.close)
            ):
                return DataValidationResult(False, "INVALID_PRICE", {"index": index})

        for index in range(1, len(candles)):
            if candles[index].event_time < candles[index - 1].event_time:
                return DataValidationResult(False, "OUT_OF_ORDER", {"index": index})

        for index in range(1, len(candles)):
            actual = candles[index].event_time - candles[index - 1].event_time
            if actual != expected:
                return DataValidationResult(
                    False,
                    "TIMESTAMP_GAP",
                    {"index": index, "expected_seconds": seconds,
                     "actual_seconds": actual.total_seconds()},
                )

        return DataValidationResult(True, details={"count": len(candles)})
