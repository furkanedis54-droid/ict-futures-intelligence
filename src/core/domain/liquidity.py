"""Immutable domain contracts for confirmed liquidity pools."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite
from typing import Optional, Tuple

from .contracts import Candlestick
from .structure import SwingPoint, SwingType


class LiquidityType(str, Enum):
    EQH = "EQH"
    EQL = "EQL"


class SweepType(str, Enum):
    BSL_SWEEP = "BSL_SWEEP"
    SSL_SWEEP = "SSL_SWEEP"


class PoolStatus(str, Enum):
    ACTIVE = "ACTIVE"
    SWEPT = "SWEPT"
    INVALIDATED = "INVALIDATED"


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class LiquidityPool:
    """A price cluster formed exclusively from confirmed swing points."""

    symbol: str
    timeframe: str
    pool_type: LiquidityType
    level_price: float
    swing_points: Tuple[SwingPoint, ...]
    created_at: datetime
    status: PoolStatus = PoolStatus.ACTIVE
    resolved_at: Optional[datetime] = None

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        if not self.timeframe:
            raise ValueError("timeframe must not be empty")
        if not isinstance(self.pool_type, LiquidityType):
            raise TypeError("pool_type must be a LiquidityType")
        if not isfinite(self.level_price) or self.level_price <= 0:
            raise ValueError("level_price must be finite and positive")
        if not isinstance(self.swing_points, tuple):
            raise TypeError("swing_points must be an immutable tuple")
        if len(self.swing_points) < 2:
            raise ValueError("a liquidity pool requires at least two swings")
        if len(set(self.swing_points)) != len(self.swing_points):
            raise ValueError("swing_points must not contain duplicates")
        required_swing_type = (
            SwingType.SWING_HIGH
            if self.pool_type is LiquidityType.EQH
            else SwingType.SWING_LOW
        )
        if any(
            swing.symbol != self.symbol
            or swing.timeframe != self.timeframe
            or swing.swing_type is not required_swing_type
            for swing in self.swing_points
        ):
            raise ValueError("all swing points must match the liquidity pool")
        expected_level = sum(
            swing.price for swing in self.swing_points
        ) / len(self.swing_points)
        if self.level_price != expected_level:
            raise ValueError("level_price must equal the mean swing price")
        _require_utc(self.created_at, "created_at")
        if self.created_at != max(
            swing.confirmed_at for swing in self.swing_points
        ):
            raise ValueError("created_at must match the latest confirmation")
        if not isinstance(self.status, PoolStatus):
            raise TypeError("status must be a PoolStatus")
        if self.status is PoolStatus.ACTIVE:
            if self.resolved_at is not None:
                raise ValueError("an ACTIVE pool cannot have resolved_at")
        else:
            if self.resolved_at is None:
                raise ValueError("a resolved pool requires resolved_at")
            _require_utc(self.resolved_at, "resolved_at")
            if self.resolved_at < self.created_at:
                raise ValueError("resolved_at cannot precede created_at")

    @property
    def is_swept(self) -> bool:
        """Compatibility view derived from the canonical lifecycle status."""
        return self.status is PoolStatus.SWEPT


@dataclass(frozen=True, slots=True)
class LiquiditySweep:
    """A wick raid confirmed at the sweeping candle's close."""

    symbol: str
    timeframe: str
    sweep_type: SweepType
    swept_level_price: float
    sweeping_candle: Candlestick
    event_time: datetime
    confirmed_at: datetime
    associated_pool: Optional[LiquidityPool] = None
    associated_swing: Optional[SwingPoint] = None

    def __post_init__(self) -> None:
        if not isinstance(self.sweep_type, SweepType):
            raise TypeError("sweep_type must be a SweepType")
        if not isfinite(self.swept_level_price) or self.swept_level_price <= 0:
            raise ValueError("swept_level_price must be finite and positive")
        if (self.associated_pool is None) == (self.associated_swing is None):
            raise ValueError("a sweep must reference exactly one liquidity target")
        if self.symbol != self.sweeping_candle.symbol:
            raise ValueError("symbol must match sweeping_candle")
        if self.timeframe != self.sweeping_candle.timeframe:
            raise ValueError("timeframe must match sweeping_candle")
        _require_utc(self.event_time, "event_time")
        _require_utc(self.confirmed_at, "confirmed_at")
        if self.event_time != self.sweeping_candle.event_time:
            raise ValueError("event_time must match sweeping_candle.event_time")
        if self.confirmed_at != self.sweeping_candle.available_at:
            raise ValueError(
                "confirmed_at must match sweeping_candle.available_at"
            )
        if self.confirmed_at <= self.event_time:
            raise ValueError("confirmed_at must be greater than event_time")

        if self.associated_pool is not None:
            self._validate_pool_target(self.associated_pool)
        elif self.associated_swing is not None:
            self._validate_swing_target(self.associated_swing)

        if self.sweep_type is SweepType.BSL_SWEEP:
            if not (
                self.sweeping_candle.high > self.swept_level_price
                and self.sweeping_candle.close <= self.swept_level_price
            ):
                raise ValueError("BSL sweep requires wick above and close at/below level")
        elif not (
            self.sweeping_candle.low < self.swept_level_price
            and self.sweeping_candle.close >= self.swept_level_price
        ):
            raise ValueError("SSL sweep requires wick below and close at/above level")

    def _validate_pool_target(self, pool: LiquidityPool) -> None:
        expected_type = (
            LiquidityType.EQH
            if self.sweep_type is SweepType.BSL_SWEEP
            else LiquidityType.EQL
        )
        if pool.pool_type is not expected_type:
            raise ValueError("pool type does not match sweep direction")
        if pool.symbol != self.symbol or pool.timeframe != self.timeframe:
            raise ValueError("associated_pool must match the sweep stream")
        if self.swept_level_price != pool.level_price:
            raise ValueError("swept_level_price must match associated_pool")
        if self.confirmed_at < pool.created_at:
            raise ValueError("associated_pool must exist before sweep confirmation")
        if self.event_time <= max(
            swing.event_time for swing in pool.swing_points
        ):
            raise ValueError("sweeping candle must occur after the pool swings")

    def _validate_swing_target(self, swing: SwingPoint) -> None:
        expected_type = (
            SwingType.SWING_HIGH
            if self.sweep_type is SweepType.BSL_SWEEP
            else SwingType.SWING_LOW
        )
        if swing.swing_type is not expected_type:
            raise ValueError("swing type does not match sweep direction")
        if swing.symbol != self.symbol or swing.timeframe != self.timeframe:
            raise ValueError("associated_swing must match the sweep stream")
        if self.swept_level_price != swing.price:
            raise ValueError("swept_level_price must match associated_swing")
        if self.confirmed_at < swing.confirmed_at:
            raise ValueError("associated_swing must be confirmed before sweep")
        if self.event_time <= swing.event_time:
            raise ValueError("sweeping candle must occur after the swing")
