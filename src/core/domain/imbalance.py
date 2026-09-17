"""Immutable domain contracts for price imbalances."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite
from typing import Optional

from .contracts import Candlestick
from .structure import MarketTrend, StructureBreak


class FVGType(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"


class FVGStatus(str, Enum):
    UNMITIGATED = "UNMITIGATED"
    PARTIALLY_MITIGATED = "PARTIALLY_MITIGATED"
    FULLY_MITIGATED = "FULLY_MITIGATED"


class OBType(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"


class OBStatus(str, Enum):
    ACTIVE = "ACTIVE"
    MITIGATED = "MITIGATED"
    INVALIDATED = "INVALIDATED"


class BreakerType(str, Enum):
    BULLISH = "BULLISH"
    BEARISH = "BEARISH"


class BreakerStatus(str, Enum):
    ACTIVE = "ACTIVE"
    MITIGATED = "MITIGATED"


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


@dataclass(frozen=True, slots=True)
class OrderBlock:
    """An opposing candle validated by a confirmed structural break."""

    symbol: str
    timeframe: str
    ob_type: OBType
    high_price: float
    low_price: float
    candle: Candlestick
    triggering_break: StructureBreak
    created_at: datetime
    status: OBStatus = OBStatus.ACTIVE
    resolved_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        if not self.timeframe:
            raise ValueError("timeframe must not be empty")
        if not isinstance(self.ob_type, OBType):
            raise TypeError("ob_type must be an OBType")
        if not isinstance(self.status, OBStatus):
            raise TypeError("status must be an OBStatus")
        if (
            not isfinite(self.high_price)
            or not isfinite(self.low_price)
            or self.low_price <= 0
            or self.high_price <= self.low_price
        ):
            raise ValueError("OB bounds must be finite, positive, and ordered")
        if self.high_price != self.candle.high or self.low_price != self.candle.low:
            raise ValueError("OB bounds must match the source candle")
        if self.symbol != self.candle.symbol:
            raise ValueError("symbol must match the source candle")
        if self.symbol != self.triggering_break.symbol:
            raise ValueError("symbol must match the triggering break")
        if self.timeframe != self.candle.timeframe:
            raise ValueError("timeframe must match the source candle")
        if self.timeframe != self.triggering_break.timeframe:
            raise ValueError("timeframe must match the triggering break")
        expected_direction = (
            MarketTrend.BULLISH
            if self.ob_type is OBType.BULLISH
            else MarketTrend.BEARISH
        )
        if self.triggering_break.direction is not expected_direction:
            raise ValueError("OB type must match the triggering break direction")
        if self.ob_type is OBType.BULLISH and self.candle.close >= self.candle.open:
            raise ValueError("a bullish OB requires a bearish source candle")
        if self.ob_type is OBType.BEARISH and self.candle.close <= self.candle.open:
            raise ValueError("a bearish OB requires a bullish source candle")
        if self.candle.event_time >= self.triggering_break.event_time:
            raise ValueError("the OB candle must precede the triggering break")
        _require_utc(self.created_at, "created_at")
        if self.created_at != self.triggering_break.confirmed_at:
            raise ValueError("created_at must equal triggering break confirmation")
        if self.status is OBStatus.ACTIVE:
            if self.resolved_at is not None:
                raise ValueError("an ACTIVE order block cannot have resolved_at")
        else:
            if self.resolved_at is None:
                raise ValueError("a resolved order block requires resolved_at")
            _require_utc(self.resolved_at, "resolved_at")
            if self.resolved_at <= self.created_at:
                raise ValueError("resolved_at must be after created_at")


@dataclass(frozen=True, slots=True)
class BreakerBlock:
    """An invalidated Order Block converted by an opposing structure break."""

    symbol: str
    timeframe: str
    breaker_type: BreakerType
    high_price: float
    low_price: float
    original_ob: OrderBlock
    invalidating_break: StructureBreak
    created_at: datetime
    status: BreakerStatus = BreakerStatus.ACTIVE
    resolved_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        if not self.timeframe:
            raise ValueError("timeframe must not be empty")
        if not isinstance(self.breaker_type, BreakerType):
            raise TypeError("breaker_type must be a BreakerType")
        if not isinstance(self.status, BreakerStatus):
            raise TypeError("status must be a BreakerStatus")
        if self.original_ob.status is not OBStatus.INVALIDATED:
            raise ValueError("a breaker requires an INVALIDATED order block")
        if self.original_ob.resolved_at != self.invalidating_break.confirmed_at:
            raise ValueError("the opposing break must cause the OB invalidation")
        if self.high_price != self.original_ob.high_price:
            raise ValueError("breaker high must match the original OB")
        if self.low_price != self.original_ob.low_price:
            raise ValueError("breaker low must match the original OB")
        if self.symbol != self.original_ob.symbol:
            raise ValueError("symbol must match the original OB")
        if self.symbol != self.invalidating_break.symbol:
            raise ValueError("symbol must match the invalidating break")
        if self.timeframe != self.original_ob.timeframe:
            raise ValueError("timeframe must match the original OB")
        if self.timeframe != self.invalidating_break.timeframe:
            raise ValueError("timeframe must match the invalidating break")

        if self.breaker_type is BreakerType.BULLISH:
            if self.original_ob.ob_type is not OBType.BEARISH:
                raise ValueError("a bullish breaker requires a bearish OB")
            if self.invalidating_break.direction is not MarketTrend.BULLISH:
                raise ValueError("a bullish breaker requires a bullish break")
            if self.invalidating_break.breaking_candle.close <= self.high_price:
                raise ValueError("the bullish break must close above the OB")
        else:
            if self.original_ob.ob_type is not OBType.BULLISH:
                raise ValueError("a bearish breaker requires a bullish OB")
            if self.invalidating_break.direction is not MarketTrend.BEARISH:
                raise ValueError("a bearish breaker requires a bearish break")
            if self.invalidating_break.breaking_candle.close >= self.low_price:
                raise ValueError("the bearish break must close below the OB")

        _require_utc(self.created_at, "created_at")
        if self.created_at != self.invalidating_break.confirmed_at:
            raise ValueError("created_at must equal invalidating break confirmation")
        if self.created_at <= self.original_ob.created_at:
            raise ValueError("breaker creation must follow OB creation")
        if self.status is BreakerStatus.ACTIVE:
            if self.resolved_at is not None:
                raise ValueError("an ACTIVE breaker cannot have resolved_at")
        else:
            if self.resolved_at is None:
                raise ValueError("a MITIGATED breaker requires resolved_at")
            _require_utc(self.resolved_at, "resolved_at")
            if self.resolved_at <= self.created_at:
                raise ValueError("resolved_at must be after created_at")
