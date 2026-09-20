"""Immutable causal participation observations for EXP-0026."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite


class RelativeVolumeBand(str, Enum):
    BELOW_CONTEXT = "BELOW_CONTEXT"
    TYPICAL = "TYPICAL"
    ELEVATED = "ELEVATED"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class ParticipationObservation:
    base_signal_id: str
    confirmed_signal_id: str
    observed_at: datetime
    mss_4h_relative_volume: float | None
    mss_4h_band: RelativeVolumeBand
    confirmation_1h_relative_volume: float | None
    confirmation_1h_band: RelativeVolumeBand
    policy_version: str

    def __post_init__(self) -> None:
        if not self.base_signal_id or not self.confirmed_signal_id or not self.policy_version:
            raise ValueError("participation observation identity fields must not be empty")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() != timedelta(0):
            raise ValueError("observed_at must use UTC")
        for ratio, band, name in (
            (self.mss_4h_relative_volume, self.mss_4h_band, "mss_4h_relative_volume"),
            (self.confirmation_1h_relative_volume, self.confirmation_1h_band, "confirmation_1h_relative_volume"),
        ):
            if ratio is not None and (not isfinite(ratio) or ratio < 0):
                raise ValueError(f"{name} must be finite and non-negative")
            if (ratio is None) != (band is RelativeVolumeBand.UNAVAILABLE):
                raise ValueError(f"{name} and band availability must agree")
