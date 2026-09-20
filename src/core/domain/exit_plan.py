"""Immutable, point-in-time exit-plan research contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isclose, isfinite
from typing import Mapping

from .signal import SignalSide


class TargetType(str, Enum):
    COUNTER_FVG = "COUNTER_FVG"
    INTERNAL_SWING = "INTERNAL_SWING"
    EXTERNAL_LIQUIDITY = "EXTERNAL_LIQUIDITY"
    HTF_LIQUIDITY = "HTF_LIQUIDITY"
    FIXED_R_FALLBACK = "FIXED_R_FALLBACK"
    LEGACY_TARGET_FALLBACK = "LEGACY_TARGET_FALLBACK"


class ExitPolicy(str, Enum):
    BASELINE = "BASELINE"
    VARIANT_A = "VARIANT_A"
    VARIANT_B = "VARIANT_B"
    DYNAMIC_RR_EXTERNAL = "DYNAMIC_RR_EXTERNAL"
    DYNAMIC_RR_HTF = "DYNAMIC_RR_HTF"


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class TargetLevel:
    price: float
    target_type: TargetType
    timeframe: str
    allocation_fraction: float
    expected_r: float
    source_reference: str
    source_available_at: datetime

    def __post_init__(self) -> None:
        if not isfinite(self.price) or self.price <= 0:
            raise ValueError("target price must be finite and positive")
        if not isinstance(self.target_type, TargetType):
            raise TypeError("target_type must be a TargetType")
        if not self.timeframe:
            raise ValueError("timeframe must not be empty")
        if not isfinite(self.allocation_fraction) or not 0 < self.allocation_fraction <= 1:
            raise ValueError("allocation_fraction must be in (0, 1]")
        if not isfinite(self.expected_r) or self.expected_r <= 0:
            raise ValueError("expected_r must be finite and positive")
        if not self.source_reference:
            raise ValueError("source_reference must not be empty")
        _require_utc(self.source_available_at, "source_available_at")


@dataclass(frozen=True, slots=True)
class ExitPlan:
    symbol: str
    timeframe: str
    side: SignalSide
    entry_price: float
    stop_loss: float
    created_at: datetime
    targets: tuple[TargetLevel, ...]
    policy: ExitPolicy
    policy_version: str = "liquidity-targets-v1"
    shadow: bool = True

    def __post_init__(self) -> None:
        if not self.symbol or not self.timeframe or not self.policy_version:
            raise ValueError("exit plan identity fields must not be empty")
        if not isinstance(self.side, SignalSide):
            raise TypeError("side must be a SignalSide")
        if not isinstance(self.policy, ExitPolicy):
            raise TypeError("policy must be an ExitPolicy")
        if not isinstance(self.shadow, bool):
            raise TypeError("shadow must be a bool")
        if (
            not isfinite(self.entry_price)
            or not isfinite(self.stop_loss)
            or self.entry_price <= 0
            or self.stop_loss <= 0
            or self.entry_price == self.stop_loss
        ):
            raise ValueError("entry and stop must be finite, positive, and distinct")
        if not isinstance(self.targets, tuple) or not self.targets:
            raise ValueError("targets must be a non-empty tuple")
        if any(not isinstance(target, TargetLevel) for target in self.targets):
            raise TypeError("targets must contain TargetLevel values")
        _require_utc(self.created_at, "created_at")
        if any(target.source_available_at > self.created_at for target in self.targets):
            raise ValueError("target evidence cannot be available after plan creation")
        if not isclose(
            sum(target.allocation_fraction for target in self.targets),
            1.0,
            rel_tol=0.0,
            abs_tol=1e-12,
        ):
            raise ValueError("target allocations must sum to 1.0")
        prices = [target.price for target in self.targets]
        if self.side is SignalSide.BUY:
            if not self.stop_loss < self.entry_price or any(price <= self.entry_price for price in prices):
                raise ValueError("BUY exit plan prices must be above entry")
            if any(current <= previous for previous, current in zip(prices, prices[1:])):
                raise ValueError("BUY targets must be strictly increasing")
        else:
            if not self.entry_price < self.stop_loss or any(price >= self.entry_price for price in prices):
                raise ValueError("SELL exit plan prices must be below entry")
            if any(current >= previous for previous, current in zip(prices, prices[1:])):
                raise ValueError("SELL targets must be strictly decreasing")
        risk = abs(self.entry_price - self.stop_loss)
        for target in self.targets:
            expected = abs(target.price - self.entry_price) / risk
            if not isclose(target.expected_r, expected, rel_tol=1e-12, abs_tol=1e-12):
                raise ValueError("target expected_r must match plan prices")


@dataclass(frozen=True, slots=True)
class ExitTradeResult:
    signal_id: str
    policy: ExitPolicy
    opened_at: datetime
    closed_at: datetime
    realized_r: float
    gross_r: float
    fees_r: float
    targets_hit: tuple[TargetType, ...]
    exit_reason: str

    def __post_init__(self) -> None:
        if not self.signal_id or not self.exit_reason:
            raise ValueError("exit result identity fields must not be empty")
        if not isinstance(self.policy, ExitPolicy):
            raise TypeError("policy must be an ExitPolicy")
        _require_utc(self.opened_at, "opened_at")
        _require_utc(self.closed_at, "closed_at")
        if self.closed_at < self.opened_at:
            raise ValueError("closed_at cannot precede opened_at")
        if any(not isfinite(value) for value in (self.realized_r, self.gross_r, self.fees_r)):
            raise ValueError("exit result R values must be finite")
        if self.fees_r < 0 or not isclose(
            self.realized_r,
            self.gross_r - self.fees_r,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ):
            raise ValueError("realized_r must equal gross_r minus fees_r")
        if not isinstance(self.targets_hit, tuple):
            raise TypeError("targets_hit must be an immutable tuple")


@dataclass(frozen=True, slots=True)
class ExitPolicyReport:
    policy: ExitPolicy
    trades: tuple[ExitTradeResult, ...]
    expectancy_r: float
    gross_expectancy_r: float
    fee_drag_r: float
    net_r: float
    max_drawdown_r: float
    win_rate: float
    profit_factor: float
    target_hits: Mapping[str, int]

    def __post_init__(self) -> None:
        if not isinstance(self.policy, ExitPolicy):
            raise TypeError("policy must be an ExitPolicy")
        if not isinstance(self.trades, tuple):
            raise TypeError("trades must be an immutable tuple")
        if any(not isfinite(value) for value in (
            self.expectancy_r, self.gross_expectancy_r, self.fee_drag_r,
            self.net_r, self.max_drawdown_r,
            self.win_rate, self.profit_factor,
        )):
            raise ValueError("exit policy metrics must be finite")
        if self.max_drawdown_r < 0 or self.fee_drag_r < 0 or not 0 <= self.win_rate <= 1:
            raise ValueError("invalid exit policy metric bounds")
