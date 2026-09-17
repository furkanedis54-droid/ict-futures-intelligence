"""Immutable domain contracts for price imbalances."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite
from typing import Optional


class FVGType(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"


class FVGStatus(str, Enum):
    UNMITIGATED = "UNMITIGATED"
    PARTIALLY_MITIGATED = "PARTIALLY_MITIGATED"
    FULLY_MITIGATED = "FULLY_MITIGATED"


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class FairValueGap:
    """A three-candle imbalance confirmed only when bar three closes."""

    symbol: str
    timeframe: str
    fvg_type: FVGType
    top_price: float
    bottom_price: float
    created_at: datetime
    status: FVGStatus = FVGStatus.UNMITIGATED
    mitigated_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        if not self.timeframe:
            raise ValueError("timeframe must not be empty")
        if not isinstance(self.fvg_type, FVGType):
            raise TypeError("fvg_type must be an FVGType")
        if not isinstance(self.status, FVGStatus):
            raise TypeError("status must be an FVGStatus")
        if (
            not isfinite(self.top_price)
            or not isfinite(self.bottom_price)
            or self.bottom_price <= 0
            or self.top_price <= self.bottom_price
        ):
            raise ValueError("FVG bounds must be finite, positive, and ordered")
        _require_utc(self.created_at, "created_at")
        if self.status is FVGStatus.UNMITIGATED:
            if self.mitigated_at is not None:
                raise ValueError("an unmitigated FVG cannot have mitigated_at")
        else:
            if self.mitigated_at is None:
                raise ValueError("a mitigated FVG requires mitigated_at")
            _require_utc(self.mitigated_at, "mitigated_at")
            if self.mitigated_at <= self.created_at:
                raise ValueError("mitigated_at must be after created_at")
