"""Observation-only contracts for forward portfolio-dependence research."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite


class PortfolioReturnQuality(str, Enum):
    LIVE = "LIVE"
    RECOVERED = "RECOVERED"


@dataclass(frozen=True, slots=True)
class PortfolioReturnObservation:
    cohort_id: str
    venue: str
    symbol: str
    timeframe: str
    event_time: datetime
    available_at: datetime
    observed_at: datetime
    previous_close: float
    close: float
    return_fraction: float
    quality: PortfolioReturnQuality
    policy_version: str

    def __post_init__(self) -> None:
        if not all((self.cohort_id, self.venue, self.symbol, self.timeframe, self.policy_version)):
            raise ValueError("portfolio return observation identity must not be empty")
        for name in ("event_time", "available_at", "observed_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() != timedelta(0):
                raise ValueError(f"{name} must use UTC")
        if self.available_at <= self.event_time:
            raise ValueError("available_at must be after event_time")
        if self.observed_at < self.available_at:
            raise ValueError("observed_at must not predate availability")
        if not isinstance(self.quality, PortfolioReturnQuality):
            raise TypeError("quality must be a PortfolioReturnQuality")
        if not isfinite(self.previous_close) or self.previous_close <= 0:
            raise ValueError("previous_close must be finite and positive")
        if not isfinite(self.close) or self.close <= 0:
            raise ValueError("close must be finite and positive")
        expected = self.close / self.previous_close - 1.0
        if not isfinite(self.return_fraction) or abs(self.return_fraction - expected) > 1e-12:
            raise ValueError("return_fraction must match close/previous_close - 1")

    @property
    def observation_id(self) -> str:
        return (
            f"{self.cohort_id}:{self.symbol}:{self.timeframe}:"
            f"{self.event_time.isoformat()}"
        )
