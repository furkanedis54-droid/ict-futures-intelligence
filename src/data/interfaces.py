"""Ports used to obtain market data without coupling to a concrete source."""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional

from core.domain import Candlestick


class BaseDataProvider(ABC):
    """Contract implemented by historical and live market-data adapters."""

    @abstractmethod
    def get_historical_candles(
        self,
        symbol: str,
        timeframe: str,
        start_time: datetime,
        end_time: datetime,
    ) -> List[Candlestick]:
        """Return candles in ascending event-time order over ``[start, end)``."""

    @abstractmethod
    def get_latest_candle(
        self, symbol: str, timeframe: str
    ) -> Optional[Candlestick]:
        """Return the latest available closed candle, if one exists."""
