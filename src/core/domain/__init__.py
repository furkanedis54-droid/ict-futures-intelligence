"""Immutable domain contracts."""

from .contracts import Candlestick, DataValidationResult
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
    "MarketTrend",
    "StructureBreak",
    "StructureBreakType",
    "StructureLevel",
    "SwingPoint",
    "SwingType",
]
