"""Immutable domain contracts for confirmed liquidity pools."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite
from typing import Tuple

from .structure import SwingPoint, SwingType


class LiquidityType(str, Enum):
    EQH = "EQH"
    EQL = "EQL"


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
    is_swept: bool = False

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
        if not isinstance(self.is_swept, bool):
            raise TypeError("is_swept must be a bool")
