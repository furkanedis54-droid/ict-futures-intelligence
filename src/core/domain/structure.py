"""Immutable domain objects for causally confirmed market structure."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite

from .contracts import Candlestick


class SwingType(str, Enum):
    SWING_HIGH = "SWING_HIGH"
    SWING_LOW = "SWING_LOW"


class StructureBreakType(str, Enum):
    BOS = "BOS"
    MSS = "MSS"


class MarketTrend(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"
    NEUTRAL = "NEUTRAL"


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class SwingPoint:
    """A structural extreme confirmed only after its right window closes."""

    symbol: str
    timeframe: str
    swing_type: SwingType
    price: float
    event_time: datetime
    confirmed_at: datetime
    bar_index: int

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        if not self.timeframe:
            raise ValueError("timeframe must not be empty")
        if not isinstance(self.swing_type, SwingType):
            raise TypeError("swing_type must be a SwingType")
        if not isfinite(self.price) or self.price <= 0:
            raise ValueError("price must be finite and positive")
        if not isinstance(self.bar_index, int) or isinstance(self.bar_index, bool):
            raise TypeError("bar_index must be an int")
        if self.bar_index < 0:
            raise ValueError("bar_index must be non-negative")
        _require_utc(self.event_time, "event_time")
        _require_utc(self.confirmed_at, "confirmed_at")
        if self.confirmed_at <= self.event_time:
            raise ValueError("confirmed_at must be greater than event_time")


@dataclass(frozen=True, slots=True)
class StructureBreak:
    """A close-confirmed break of an already confirmed swing level."""

    symbol: str
    timeframe: str
    break_type: StructureBreakType
    direction: MarketTrend
    broken_swing: SwingPoint
    breaking_candle: Candlestick
    event_time: datetime
    confirmed_at: datetime

    def __post_init__(self) -> None:
        if not isinstance(self.break_type, StructureBreakType):
            raise TypeError("break_type must be a StructureBreakType")
        if not isinstance(self.direction, MarketTrend):
            raise TypeError("direction must be a MarketTrend")
        if self.direction is MarketTrend.NEUTRAL:
            raise ValueError("a structure break direction cannot be NEUTRAL")
        if self.symbol != self.broken_swing.symbol:
            raise ValueError("symbol must match broken_swing")
        if self.symbol != self.breaking_candle.symbol:
            raise ValueError("symbol must match breaking_candle")
        if self.timeframe != self.broken_swing.timeframe:
            raise ValueError("timeframe must match broken_swing")
        if self.timeframe != self.breaking_candle.timeframe:
            raise ValueError("timeframe must match breaking_candle")
        _require_utc(self.event_time, "event_time")
        _require_utc(self.confirmed_at, "confirmed_at")
        if self.event_time != self.breaking_candle.event_time:
            raise ValueError("event_time must match breaking_candle.event_time")
        if self.confirmed_at != self.breaking_candle.available_at:
            raise ValueError(
                "confirmed_at must match breaking_candle.available_at"
            )
        if self.confirmed_at <= self.event_time:
            raise ValueError("confirmed_at must be greater than event_time")
        if self.confirmed_at < self.broken_swing.confirmed_at:
            raise ValueError("broken_swing must be confirmed before use")
        if (
            self.direction is MarketTrend.BULLISH
            and self.breaking_candle.close <= self.broken_swing.price
        ):
            raise ValueError("bullish break requires close above swing price")
        if (
            self.direction is MarketTrend.BEARISH
            and self.breaking_candle.close >= self.broken_swing.price
        ):
            raise ValueError("bearish break requires close below swing price")
