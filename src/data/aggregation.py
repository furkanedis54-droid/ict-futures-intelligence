"""Causal aggregation of closed base candles into higher timeframes."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import re
from typing import List

from core.domain import Candlestick
from data.validation import DataValidator


class TimeframeAggregator:
    """Build UTC-aligned HTF candles only after their periods have closed."""

    _TARGET_SECONDS = {
        "5m": 5 * 60,
        "15m": 15 * 60,
        "1h": 60 * 60,
        "4h": 4 * 60 * 60,
        "1d": 24 * 60 * 60,
    }

    def aggregate_candles(
        self,
        base_candles: List[Candlestick],
        target_timeframe: str,
    ) -> List[Candlestick]:
        if target_timeframe not in self._TARGET_SECONDS:
            raise ValueError(f"unsupported target timeframe: {target_timeframe}")
        if not base_candles:
            return []

        ordered = sorted(base_candles, key=lambda candle: candle.event_time)
        validation = DataValidator().validate_candlesticks(ordered)
        if not validation.is_valid:
            raise ValueError(f"invalid base candles: {validation.error_type}")

        base_seconds = self._timeframe_seconds(ordered[0].timeframe)
        target_seconds = self._TARGET_SECONDS[target_timeframe]
        if target_seconds < base_seconds or target_seconds % base_seconds != 0:
            raise ValueError(
                "target timeframe must be an exact multiple of base timeframe"
            )

        grouped: dict[datetime, List[Candlestick]] = defaultdict(list)
        for candle in ordered:
            bucket_start_seconds = (
                int(candle.event_time.timestamp()) // target_seconds
            ) * target_seconds
            bucket_start = datetime.fromtimestamp(
                bucket_start_seconds, tz=timezone.utc
            )
            grouped[bucket_start].append(candle)

        expected_count = target_seconds // base_seconds
        base_interval = timedelta(seconds=base_seconds)
        target_interval = timedelta(seconds=target_seconds)
        aggregated: List[Candlestick] = []

        for bucket_start in sorted(grouped):
            candles = grouped[bucket_start]
            bucket_close = bucket_start + target_interval
            expected_event_times = [
                bucket_start + index * base_interval
                for index in range(expected_count)
            ]
            actual_event_times = [candle.event_time for candle in candles]

            if actual_event_times != expected_event_times:
                continue
            last_candle = candles[-1]
            if last_candle.available_at < bucket_close:
                continue

            aggregated.append(
                Candlestick(
                    symbol=candles[0].symbol,
                    timeframe=target_timeframe,
                    event_time=bucket_start,
                    available_at=last_candle.available_at,
                    open=candles[0].open,
                    high=max(candle.high for candle in candles),
                    low=min(candle.low for candle in candles),
                    close=last_candle.close,
                    volume=sum(candle.volume for candle in candles),
                )
            )

        return aggregated

    @staticmethod
    def _timeframe_seconds(timeframe: str) -> int:
        match = re.fullmatch(r"([1-9][0-9]*)([smhdw])", timeframe)
        if match is None:
            raise ValueError(f"unsupported base timeframe: {timeframe}")
        return int(match[1]) * {
            "s": 1,
            "m": 60,
            "h": 3_600,
            "d": 86_400,
            "w": 604_800,
        }[match[2]]
