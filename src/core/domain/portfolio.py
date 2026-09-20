"""Immutable position and portfolio state contracts."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite
from typing import Optional, Tuple


class PositionSide(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"


class PositionStatus(str, Enum):
    OPEN = "OPEN"
    CLOSED = "CLOSED"


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class Position:
    """An immutable position snapshot with structural exit levels."""

    position_id: str
    symbol: str
    side: PositionSide
    entry_price: float
    size: float
    stop_loss: float
    take_profit: float
    opened_at: datetime
    closed_at: Optional[datetime] = None
    exit_price: Optional[float] = None
    status: PositionStatus = PositionStatus.OPEN
    realized_pnl: float = 0.0

    def __post_init__(self) -> None:
        if not self.position_id:
            raise ValueError("position_id must not be empty")
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        if not isinstance(self.side, PositionSide):
            raise TypeError("side must be a PositionSide")
        if not isinstance(self.status, PositionStatus):
            raise TypeError("status must be a PositionStatus")
        if not isfinite(self.size) or self.size <= 0:
            raise ValueError("size must be finite and positive")
        prices = (self.entry_price, self.stop_loss, self.take_profit)
        if any(not isfinite(price) or price <= 0 for price in prices):
            raise ValueError("position prices must be finite and positive")
        if self.side is PositionSide.LONG:
            if not self.stop_loss < self.entry_price < self.take_profit:
                raise ValueError("LONG requires stop < entry < target")
        elif not self.take_profit < self.entry_price < self.stop_loss:
            raise ValueError("SHORT requires target < entry < stop")
        if not isfinite(self.realized_pnl):
            raise ValueError("realized_pnl must be finite")
        _require_utc(self.opened_at, "opened_at")
        if self.status is PositionStatus.OPEN:
            if self.closed_at is not None or self.exit_price is not None:
                raise ValueError("an OPEN position cannot have exit data")
            if self.realized_pnl != 0.0:
                raise ValueError("an OPEN position cannot have realized PnL")
        else:
            if self.closed_at is None or self.exit_price is None:
                raise ValueError("a CLOSED position requires exit data")
            _require_utc(self.closed_at, "closed_at")
            if self.closed_at < self.opened_at:
                raise ValueError("closed_at cannot precede opened_at")
            if not isfinite(self.exit_price) or self.exit_price <= 0:
                raise ValueError("exit_price must be finite and positive")


@dataclass(frozen=True, slots=True)
class PortfolioState:
    """A point-in-time immutable portfolio valuation."""

    timestamp: datetime
    balance: float
    equity: float
    free_margin: float
    open_positions: Tuple[Position, ...]

    def __post_init__(self) -> None:
        _require_utc(self.timestamp, "timestamp")
        if any(
            not isfinite(value)
            for value in (self.balance, self.equity, self.free_margin)
        ):
            raise ValueError("portfolio values must be finite")
        if self.free_margin < 0:
            raise ValueError("free_margin cannot be negative")
        if not isinstance(self.open_positions, tuple):
            raise TypeError("open_positions must be an immutable tuple")
        if any(position.status is not PositionStatus.OPEN for position in self.open_positions):
            raise ValueError("open_positions may contain only OPEN positions")
