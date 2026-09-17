"""Foundational, infrastructure-independent market data contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, Optional


def _require_utc(value: datetime, field_name: str) -> None:
    """Reject naive and non-UTC timestamps at the domain boundary."""
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class Candlestick:
    """An immutable candle known to the system at ``available_at``."""

    symbol: str
    timeframe: str
    event_time: datetime
    available_at: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float

    def __post_init__(self) -> None:
        _require_utc(self.event_time, "event_time")
        _require_utc(self.available_at, "available_at")
        if self.available_at < self.event_time:
            raise ValueError("available_at must be greater than or equal to event_time")


@dataclass(frozen=True, slots=True)
class DataValidationResult:
    """Immutable result produced by a market-data validation check."""

    is_valid: bool
    error_type: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)
