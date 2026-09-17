"""Immutable domain contracts."""

from .contracts import Candlestick, DataValidationResult
from .structure import (
    MarketTrend,
    StructureBreak,
    StructureBreakType,
    SwingPoint,
    SwingType,
)

__all__ = [
    "Candlestick",
    "DataValidationResult",
    "MarketTrend",
    "StructureBreak",
    "StructureBreakType",
    "SwingPoint",
    "SwingType",
]
