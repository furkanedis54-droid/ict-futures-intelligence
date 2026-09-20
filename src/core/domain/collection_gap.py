"""Immutable operational facts for missed closed-bar collection windows."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum


class CollectionGapStatus(str, Enum):
    FULLY_RECOVERED = "FULLY_RECOVERED"
    PARTIALLY_RECOVERED = "PARTIALLY_RECOVERED"
    UNRECOVERED = "UNRECOVERED"


@dataclass(frozen=True, slots=True)
class CollectionDataGap:
    symbol: str
    timeframe: str
    missing_from: datetime
    missing_to: datetime
    detected_at: datetime
    expected_bars: int
    recovered_bars: int
    status: CollectionGapStatus
    policy_version: str = "closed-bar-gap-recovery-v1"

    def __post_init__(self) -> None:
        if not self.symbol or not self.timeframe or not self.policy_version:
            raise ValueError("collection gap identity must not be empty")
        for name in ("missing_from", "missing_to", "detected_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() != timedelta(0):
                raise ValueError(f"{name} must use UTC")
        if self.missing_to < self.missing_from:
            raise ValueError("missing_to cannot precede missing_from")
        if self.expected_bars <= 0:
            raise ValueError("expected_bars must be positive")
        if not 0 <= self.recovered_bars <= self.expected_bars:
            raise ValueError("recovered_bars must be within the expected range")
        expected_status = (
            CollectionGapStatus.FULLY_RECOVERED
            if self.recovered_bars == self.expected_bars
            else CollectionGapStatus.UNRECOVERED
            if self.recovered_bars == 0
            else CollectionGapStatus.PARTIALLY_RECOVERED
        )
        if self.status is not expected_status:
            raise ValueError("collection gap status does not match recovered bars")
