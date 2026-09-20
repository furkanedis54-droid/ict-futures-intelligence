"""Immutable observation contract for EXP-0025 PD-array quality labels."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite


class DailyValueLocation(str, Enum):
    ALIGNED = "ALIGNED"
    MISALIGNED = "MISALIGNED"
    UNAVAILABLE = "UNAVAILABLE"


class FVGWidthBand(str, Enum):
    NARROW = "NARROW"
    BALANCED = "BALANCED"
    WIDE = "WIDE"
    UNAVAILABLE = "UNAVAILABLE"


class FVGBodyBand(str, Enum):
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class PDArrayQualityObservation:
    base_signal_id: str
    confirmed_signal_id: str
    observed_at: datetime
    daily_value_location: DailyValueLocation
    daily_range_position: float | None
    fvg_width_atr20: float | None
    fvg_width_band: FVGWidthBand
    fvg_middle_body_fraction: float | None
    fvg_body_band: FVGBodyBand
    aligned_active_ob_overlap: bool
    aligned_active_breaker_overlap: bool
    policy_version: str

    def __post_init__(self) -> None:
        if not self.base_signal_id or not self.confirmed_signal_id or not self.policy_version:
            raise ValueError("PD-array observation identity fields must not be empty")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() != timedelta(0):
            raise ValueError("observed_at must use UTC")
        for value, name in (
            (self.daily_range_position, "daily_range_position"),
            (self.fvg_width_atr20, "fvg_width_atr20"),
            (self.fvg_middle_body_fraction, "fvg_middle_body_fraction"),
        ):
            if value is not None and not isfinite(value):
                raise ValueError(f"{name} must be finite when present")
        if (self.fvg_width_atr20 is None) != (self.fvg_width_band is FVGWidthBand.UNAVAILABLE):
            raise ValueError("FVG width value and band availability must agree")
        if (self.fvg_middle_body_fraction is None) != (self.fvg_body_band is FVGBodyBand.UNAVAILABLE):
            raise ValueError("FVG body value and band availability must agree")
