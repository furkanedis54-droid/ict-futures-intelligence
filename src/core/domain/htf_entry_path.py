"""Immutable diagnostics for a causally filled HTF trade path."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite

from .htf_replay import HTFReplayOutcome


@dataclass(frozen=True, slots=True)
class HTFEntryPathAudit:
    signal_id: str
    symbol: str
    outcome: HTFReplayOutcome
    opened_at: datetime
    closed_at: datetime
    time_to_fill_hours: float
    holding_hours: float
    pre_exit_mfe_r: float
    pre_exit_mae_r: float
    reached_0_5r_before_exit: bool
    reached_1r_before_exit: bool
    reached_1_5r_before_exit: bool

    def __post_init__(self) -> None:
        if not self.signal_id or not self.symbol:
            raise ValueError("entry-path identity fields must not be empty")
        for name in ("opened_at", "closed_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() != timedelta(0):
                raise ValueError(f"{name} must use UTC")
        if self.closed_at < self.opened_at:
            raise ValueError("closed_at must not precede opened_at")
        values = (
            self.time_to_fill_hours,
            self.holding_hours,
            self.pre_exit_mfe_r,
            self.pre_exit_mae_r,
        )
        if any(not isfinite(value) or value < 0 for value in values):
            raise ValueError("entry-path measurements must be finite and non-negative")
