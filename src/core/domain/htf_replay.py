"""Immutable outcomes for causal HTF limit-order replay."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite

from .signal import SignalSide


class HTFReplayOutcome(str, Enum):
    EXPIRED_UNFILLED = "EXPIRED_UNFILLED"
    CENSORED_UNFILLED_END_OF_DATA = "CENSORED_UNFILLED_END_OF_DATA"
    ENTRY_BAR_STOP_AMBIGUITY = "ENTRY_BAR_STOP_AMBIGUITY"
    STOP_LOSS = "STOP_LOSS"
    TAKE_PROFIT = "TAKE_PROFIT"
    BREAKEVEN_STOP = "BREAKEVEN_STOP"
    CENSORED_END_OF_DATA = "CENSORED_END_OF_DATA"


@dataclass(frozen=True, slots=True)
class HTFTradeReplayResult:
    signal_id: str
    symbol: str
    side: SignalSide
    structural_rr: float
    outcome: HTFReplayOutcome
    created_at: datetime
    opened_at: datetime | None
    closed_at: datetime
    gross_r: float | None
    fees_r: float | None
    net_r: float | None
    htf_trend_aligned: bool
    htf_key_zone_aligned: bool

    def __post_init__(self) -> None:
        if not self.signal_id or not self.symbol:
            raise ValueError("replay identity must not be empty")
        if not isinstance(self.side, SignalSide):
            raise TypeError("side must be a SignalSide")
        if not isfinite(self.structural_rr) or self.structural_rr <= 0:
            raise ValueError("structural_rr must be finite and positive")
        for name, value in (
            ("created_at", self.created_at),
            ("closed_at", self.closed_at),
        ):
            if value.tzinfo is None or value.utcoffset() != timedelta(0):
                raise ValueError(f"{name} must use UTC")
        if self.opened_at is not None and (
            self.opened_at.tzinfo is None
            or self.opened_at.utcoffset() != timedelta(0)
        ):
            raise ValueError("opened_at must use UTC")
        values = (self.gross_r, self.fees_r, self.net_r)
        if any(value is not None and not isfinite(value) for value in values):
            raise ValueError("R values must be finite when provided")
        terminal_without_trade = self.outcome in {
            HTFReplayOutcome.EXPIRED_UNFILLED,
            HTFReplayOutcome.CENSORED_UNFILLED_END_OF_DATA,
        }
        censored = self.outcome is HTFReplayOutcome.CENSORED_END_OF_DATA
        if terminal_without_trade and self.opened_at is not None:
            raise ValueError("an unfilled result cannot have opened_at")
        if not terminal_without_trade and self.opened_at is None:
            raise ValueError("a filled result requires opened_at")
        if terminal_without_trade or censored:
            if any(value is not None for value in values):
                raise ValueError("unfilled/censored results must not report realized R")
        elif any(value is None for value in values):
            raise ValueError("closed trades require gross, fee, and net R")
