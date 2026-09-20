"""Immutable contracts for prospective HTF shadow positions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite

from .signal import SignalSide


class ShadowTradeOutcome(str, Enum):
    OPEN = "OPEN"
    STOP_LOSS = "STOP_LOSS"
    TAKE_PROFIT = "TAKE_PROFIT"
    SAME_BAR_STOP_TARGET_AMBIGUITY = "SAME_BAR_STOP_TARGET_AMBIGUITY"


@dataclass(frozen=True, slots=True)
class HTFShadowTradePlan:
    trade_id: str
    base_signal_id: str
    confirmation_signal_id: str
    symbol: str
    side: SignalSide
    entry_price: float
    stop_loss: float
    take_profit: float
    opened_at: datetime
    commission_rate: float
    policy_version: str

    def __post_init__(self) -> None:
        if not all((self.trade_id, self.base_signal_id, self.confirmation_signal_id, self.symbol, self.policy_version)):
            raise ValueError("shadow trade identity fields must not be empty")
        if self.opened_at.tzinfo is None or self.opened_at.utcoffset() != timedelta(0):
            raise ValueError("opened_at must use UTC")
        if any(not isfinite(value) or value <= 0 for value in (self.entry_price, self.stop_loss, self.take_profit)):
            raise ValueError("shadow trade prices must be finite and positive")
        valid = (
            self.stop_loss < self.entry_price < self.take_profit
            if self.side is SignalSide.BUY
            else self.take_profit < self.entry_price < self.stop_loss
        )
        if not valid:
            raise ValueError("shadow trade prices have invalid geometry")
        if not isfinite(self.commission_rate) or not 0 <= self.commission_rate < 1:
            raise ValueError("commission_rate must be in [0, 1)")

    @property
    def structural_rr(self) -> float:
        return abs(self.take_profit - self.entry_price) / abs(
            self.entry_price - self.stop_loss
        )


@dataclass(frozen=True, slots=True)
class HTFShadowTradeObservation:
    trade_id: str
    observed_at: datetime
    outcome: ShadowTradeOutcome
    mfe_r: float
    mae_r: float
    gross_r: float | None
    fees_r: float | None
    net_r: float | None

    def __post_init__(self) -> None:
        if not self.trade_id:
            raise ValueError("trade_id must not be empty")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() != timedelta(0):
            raise ValueError("observed_at must use UTC")
        if self.mfe_r < 0 or self.mae_r < 0:
            raise ValueError("MFE and MAE must be non-negative")
        closed = self.outcome is not ShadowTradeOutcome.OPEN
        if closed != all(value is not None for value in (self.gross_r, self.fees_r, self.net_r)):
            raise ValueError("only terminal observations contain realized R")
