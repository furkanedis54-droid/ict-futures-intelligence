"""Immutable contracts for causal active-trade-management research."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite
from typing import Mapping


class TradeManagementPolicy(str, Enum):
    STATIC_BASELINE = "STATIC_BASELINE"
    BREAKEVEN_AFTER_1R = "BREAKEVEN_AFTER_1R"
    SCALE_50_AT_1R_THEN_BREAKEVEN = "SCALE_50_AT_1R_THEN_BREAKEVEN"
    LOCK_1R_AFTER_1_5R = "LOCK_1R_AFTER_1_5R"


class ManagementAction(str, Enum):
    SCALE_OUT_1R = "SCALE_OUT_1R"
    ARM_BREAKEVEN_NEXT_BAR = "ARM_BREAKEVEN_NEXT_BAR"
    ARM_LOCKED_1R_NEXT_BAR = "ARM_LOCKED_1R_NEXT_BAR"


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class ManagedTradeResult:
    signal_id: str
    policy: TradeManagementPolicy
    opened_at: datetime
    closed_at: datetime
    realized_r: float
    gross_r: float
    fees_r: float
    exit_reason: str
    actions: tuple[ManagementAction, ...]

    def __post_init__(self) -> None:
        if not self.signal_id or not self.exit_reason:
            raise ValueError("managed trade identity fields must not be empty")
        if not isinstance(self.policy, TradeManagementPolicy):
            raise TypeError("policy must be a TradeManagementPolicy")
        _require_utc(self.opened_at, "opened_at")
        _require_utc(self.closed_at, "closed_at")
        if self.closed_at < self.opened_at:
            raise ValueError("closed_at cannot precede opened_at")
        if any(not isfinite(value) for value in (self.realized_r, self.gross_r, self.fees_r)):
            raise ValueError("managed trade values must be finite")
        if self.fees_r < 0:
            raise ValueError("fees_r cannot be negative")
        if not isinstance(self.actions, tuple):
            raise TypeError("actions must be an immutable tuple")


@dataclass(frozen=True, slots=True)
class TradeManagementReport:
    policy: TradeManagementPolicy
    trades: tuple[ManagedTradeResult, ...]
    expectancy_r: float
    gross_expectancy_r: float
    fee_drag_r: float
    net_r: float
    max_drawdown_r: float
    win_rate: float
    profit_factor: float
    action_counts: Mapping[str, int]

    def __post_init__(self) -> None:
        if not isinstance(self.policy, TradeManagementPolicy):
            raise TypeError("policy must be a TradeManagementPolicy")
        if not isinstance(self.trades, tuple):
            raise TypeError("trades must be an immutable tuple")
        values = (
            self.expectancy_r,
            self.gross_expectancy_r,
            self.fee_drag_r,
            self.net_r,
            self.max_drawdown_r,
            self.win_rate,
            self.profit_factor,
        )
        if any(not isfinite(value) for value in values):
            raise ValueError("trade-management metrics must be finite")
        if self.fee_drag_r < 0 or self.max_drawdown_r < 0 or not 0 <= self.win_rate <= 1:
            raise ValueError("invalid trade-management metric bounds")
