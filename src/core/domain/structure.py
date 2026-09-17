"""Immutable domain objects for causally confirmed market structure."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite


class SwingType(str, Enum):
    SWING_HIGH = "SWING_HIGH"
    SWING_LOW = "SWING_LOW"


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
