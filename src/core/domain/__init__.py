"""Immutable domain contracts."""

from .contracts import Candlestick, DataValidationResult
from .liquidity import LiquidityPool, LiquidityType
from .structure import (
    DealingRange,
    MarketTrend,
    StructureBreak,
    StructureBreakType,
    StructureLevel,
    SwingPoint,
    SwingType,
)

__all__ = [
    "Candlestick",
    "DataValidationResult",
    "DealingRange",
    "LiquidityPool",
    "LiquidityType",
    "MarketTrend",
    "StructureBreak",
    "StructureBreakType",
    "StructureLevel",
    "SwingPoint",
    "SwingType",
]
