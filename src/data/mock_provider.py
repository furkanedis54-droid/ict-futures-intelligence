"""Deterministic synthetic adapter for tests and local development."""

from collections.abc import Callable
from datetime import datetime, timedelta, timezone
import re
from typing import List, Optional

from core.domain import Candlestick
from data.interfaces import BaseDataProvider


class MockDataProvider(BaseDataProvider):
    """Generate valid candles without network, exchange, or database access."""

    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def get_historical_candles(
        self,
        symbol: str,
        timeframe: str,
        start_time: datetime,
        end_time: datetime,
    ) -> List[Candlestick]:
        self._require_utc(start_time, "start_time")
        self._require_utc(end_time, "end_time")
        interval = self._parse_timeframe(timeframe)
        if end_time <= start_time:
            return []

        candles: List[Candlestick] = []
        event_time = start_time
        index = 0
        while event_time < end_time:
            candles.append(
                self._make_candle(
                    symbol,
                    timeframe,
                    event_time,
                    event_time + interval,
                    index,
                )
            )
            event_time += interval
            index += 1
        return candles

    def get_latest_candle(
        self, symbol: str, timeframe: str
    ) -> Optional[Candlestick]:
        interval = self._parse_timeframe(timeframe)
        now = self._clock()
        self._require_utc(now, "clock result")
        interval_seconds = int(interval.total_seconds())
        closed_at_seconds = int(now.timestamp()) // interval_seconds * interval_seconds
        available_at = datetime.fromtimestamp(closed_at_seconds, tz=timezone.utc)
        event_time = available_at - interval
        return self._make_candle(
            symbol, timeframe, event_time, available_at, 0
        )

    @staticmethod
    def _parse_timeframe(timeframe: str) -> timedelta:
        match = re.fullmatch(r"([1-9][0-9]*)([smhdw])", timeframe)
        if match is None:
            raise ValueError(f"unsupported timeframe: {timeframe}")
        seconds = int(match[1]) * {
            "s": 1,
            "m": 60,
            "h": 3_600,
            "d": 86_400,
            "w": 604_800,
        }[match[2]]
        try:
            return timedelta(seconds=seconds)
        except OverflowError as error:
            raise ValueError(f"unsupported timeframe: {timeframe}") from error

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")

    @staticmethod
    def _make_candle(
        symbol: str,
        timeframe: str,
        event_time: datetime,
        available_at: datetime,
        index: int,
    ) -> Candlestick:
        symbol_offset = sum(ord(character) for character in symbol) % 100
        open_price = 100.0 + symbol_offset + index
        close_price = open_price + 0.25
        return Candlestick(
            symbol=symbol,
            timeframe=timeframe,
            event_time=event_time,
            available_at=available_at,
            open=open_price,
            high=close_price + 0.5,
            low=open_price - 0.5,
            close=close_price,
            volume=1_000.0 + index,
        )
