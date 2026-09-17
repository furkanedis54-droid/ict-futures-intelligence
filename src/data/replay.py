"""Deterministic candle replay driven only by recorded market timestamps."""

from datetime import datetime
from typing import Iterator

from core.domain import Candlestick
from data.interfaces import BaseDataProvider


class DeterministicReplayEngine:
    """Replay a fixed historical interval without consulting wall time."""

    def __init__(
        self,
        provider: BaseDataProvider,
        symbol: str,
        timeframe: str,
        start_time: datetime,
        end_time: datetime,
    ) -> None:
        self._provider = provider
        self._symbol = symbol
        self._timeframe = timeframe
        self._start_time = start_time
        self._end_time = end_time

    def stream(self) -> Iterator[Candlestick]:
        """Yield one candle at a time in strictly increasing event-time order."""
        candles = self._provider.get_historical_candles(
            symbol=self._symbol,
            timeframe=self._timeframe,
            start_time=self._start_time,
            end_time=self._end_time,
        )
        ordered_candles = sorted(candles, key=lambda candle: candle.event_time)

        previous_event_time: datetime | None = None
        for candle in ordered_candles:
            if (
                previous_event_time is not None
                and candle.event_time <= previous_event_time
            ):
                raise ValueError(
                    "Non-chronological event time detected in replay stream"
                )
            previous_event_time = candle.event_time
            yield candle
