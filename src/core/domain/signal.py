"""Immutable strategy signal contracts."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isclose, isfinite
from typing import Optional

from .contracts import Candlestick


class SignalSide(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class EntryPolicy(str, Enum):
    PROXIMAL_EDGE = "PROXIMAL_EDGE"
    CONSEQUENT_ENCROACHMENT = "CONSEQUENT_ENCROACHMENT"
    MARKET_CONFIRMATION = "MARKET_CONFIRMATION"


class SignalStatus(str, Enum):
    PENDING = "PENDING"
    TRIGGERED = "TRIGGERED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"


def trade_signal_id(signal: "TradeSignal") -> str:
    """Return the canonical identity of a frozen signal proposal."""
    return (
        f"{signal.symbol}:{signal.timeframe}:{signal.created_at.isoformat()}:"
        f"{signal.side.value}:{signal.entry_price!r}:{signal.stop_loss!r}:"
        f"{signal.take_profit!r}:{signal.setup_type}"
    )


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class TradeSignal:
    """A closed-bar strategy proposal; it is not risk or execution approval."""

    symbol: str
    timeframe: str
    side: SignalSide
    entry_price: float
    stop_loss: float
    take_profit: float
    risk_reward_ratio: float
    trigger_candle: Candlestick
    created_at: datetime
    setup_type: str = "ICT_PO3_SWEEP_MSS"
    entry_policy: EntryPolicy = EntryPolicy.PROXIMAL_EDGE
    status: SignalStatus = SignalStatus.PENDING
    confluence_score: float = 0.0
    htf_trend_aligned: bool = False
    htf_key_zone_aligned: bool = False
    resolved_at: Optional[datetime] = None

    @property
    def take_profit_1(self) -> float:
        """Return the 1.5R scale-out level without replacing the final thesis target."""
        risk = abs(self.entry_price - self.stop_loss)
        reward = min(1.5, self.risk_reward_ratio) * risk
        return (
            self.entry_price + reward
            if self.side is SignalSide.BUY
            else self.entry_price - reward
        )

    @property
    def take_profit_2(self) -> float:
        """Return the structural target used to validate the proposal's R:R."""
        return self.take_profit

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        if not self.timeframe:
            raise ValueError("timeframe must not be empty")
        if not isinstance(self.side, SignalSide):
            raise TypeError("side must be a SignalSide")
        if not isinstance(self.entry_policy, EntryPolicy):
            raise TypeError("entry_policy must be an EntryPolicy")
        if not isinstance(self.status, SignalStatus):
            raise TypeError("status must be a SignalStatus")
        if not self.setup_type:
            raise ValueError("setup_type must not be empty")
        if (
            not isfinite(self.confluence_score)
            or not 0.0 <= self.confluence_score <= 1.0
        ):
            raise ValueError("confluence_score must be between 0.0 and 1.0")
        if not isinstance(self.htf_trend_aligned, bool):
            raise TypeError("htf_trend_aligned must be a bool")
        if not isinstance(self.htf_key_zone_aligned, bool):
            raise TypeError("htf_key_zone_aligned must be a bool")
        prices = (self.entry_price, self.stop_loss, self.take_profit)
        if any(not isfinite(price) or price <= 0 for price in prices):
            raise ValueError("signal prices must be finite and positive")
        if not isfinite(self.risk_reward_ratio) or self.risk_reward_ratio <= 0:
            raise ValueError("risk_reward_ratio must be finite and positive")
        if self.side is SignalSide.BUY:
            if not self.stop_loss < self.entry_price < self.take_profit:
                raise ValueError("BUY requires stop < entry < target")
        elif not self.take_profit < self.entry_price < self.stop_loss:
            raise ValueError("SELL requires target < entry < stop")

        expected_rr = (self.take_profit - self.entry_price) / (
            self.entry_price - self.stop_loss
        )
        if not isclose(
            self.risk_reward_ratio,
            expected_rr,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ):
            raise ValueError("risk_reward_ratio must match signal prices")
        if self.symbol != self.trigger_candle.symbol:
            raise ValueError("symbol must match trigger_candle")
        if self.timeframe != self.trigger_candle.timeframe:
            raise ValueError("timeframe must match trigger_candle")
        _require_utc(self.created_at, "created_at")
        if self.created_at != self.trigger_candle.available_at:
            raise ValueError("created_at must equal trigger candle availability")
        if self.status is SignalStatus.PENDING:
            if self.resolved_at is not None:
                raise ValueError("a PENDING signal cannot have resolved_at")
        else:
            if self.resolved_at is None:
                raise ValueError("a terminal signal requires resolved_at")
            _require_utc(self.resolved_at, "resolved_at")
            if self.resolved_at <= self.created_at:
                raise ValueError("resolved_at must be after created_at")
