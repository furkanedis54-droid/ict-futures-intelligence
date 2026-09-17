"""Immutable order and simulated execution contracts."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite
from typing import Optional

from .signal import SignalSide


class OrderType(str, Enum):
    LIMIT = "LIMIT"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class Order:
    """A unit-sized limit order snapshot used by deterministic simulation."""

    order_id: str
    signal_id: str
    symbol: str
    side: SignalSide
    price: float
    stop_loss: float
    take_profit: float
    created_at: datetime
    order_type: OrderType = OrderType.LIMIT
    status: OrderStatus = OrderStatus.PENDING
    filled_at: Optional[datetime] = None
    fill_price: Optional[float] = None
    commission_paid: float = 0.0

    def __post_init__(self) -> None:
        if not self.order_id:
            raise ValueError("order_id must not be empty")
        if not self.signal_id:
            raise ValueError("signal_id must not be empty")
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        if not isinstance(self.side, SignalSide):
            raise TypeError("side must be a SignalSide")
        if not isinstance(self.order_type, OrderType):
            raise TypeError("order_type must be an OrderType")
        if not isinstance(self.status, OrderStatus):
            raise TypeError("status must be an OrderStatus")
        prices = (self.price, self.stop_loss, self.take_profit)
        if any(not isfinite(price) or price <= 0 for price in prices):
            raise ValueError("order prices must be finite and positive")
        if self.side is SignalSide.BUY:
            if not self.stop_loss < self.price < self.take_profit:
                raise ValueError("BUY requires stop < limit < target")
        elif not self.take_profit < self.price < self.stop_loss:
            raise ValueError("SELL requires target < limit < stop")
        _require_utc(self.created_at, "created_at")
        if not isfinite(self.commission_paid) or self.commission_paid < 0:
            raise ValueError("commission_paid must be finite and non-negative")

        if self.status is OrderStatus.FILLED:
            if self.filled_at is None or self.fill_price is None:
                raise ValueError("a FILLED order requires fill data")
            _require_utc(self.filled_at, "filled_at")
            if self.filled_at <= self.created_at:
                raise ValueError("filled_at must be after created_at")
            if not isfinite(self.fill_price) or self.fill_price <= 0:
                raise ValueError("fill_price must be finite and positive")
        else:
            if self.filled_at is not None or self.fill_price is not None:
                raise ValueError("an unfilled order cannot contain fill data")
            if self.commission_paid != 0.0:
                raise ValueError("an unfilled order cannot contain commission")
