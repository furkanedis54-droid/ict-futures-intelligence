"""Research contracts for the Daily/4H/1H ICT swing funnel."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite

from .structure import MarketTrend, StructureBreakType


class HTFSwingRejectReason(str, Enum):
    NO_DAILY_TREND = "NO_DAILY_TREND"
    DAILY_TREND_MISMATCH = "DAILY_TREND_MISMATCH"
    NO_DAILY_VALUE_RANGE = "NO_DAILY_VALUE_RANGE"
    OUTSIDE_DAILY_VALUE_ZONE = "OUTSIDE_DAILY_VALUE_ZONE"
    NO_4H_MSS = "NO_4H_MSS"
    MSS_BODY_FRACTION_BELOW_MINIMUM = "MSS_BODY_FRACTION_BELOW_MINIMUM"
    MSS_BREAK_EXTENSION_BELOW_MINIMUM = "MSS_BREAK_EXTENSION_BELOW_MINIMUM"
    NO_1H_FVG = "NO_1H_FVG"
    NO_EXTERNAL_TARGET = "NO_EXTERNAL_TARGET"
    INVALID_PRICE_GEOMETRY = "INVALID_PRICE_GEOMETRY"
    RR_BELOW_MINIMUM = "RR_BELOW_MINIMUM"
    DUPLICATE_ENTRY_SUPERSEDED = "DUPLICATE_ENTRY_SUPERSEDED"
    SWEEP_RECLAIM_BELOW_MINIMUM = "SWEEP_RECLAIM_BELOW_MINIMUM"


@dataclass(frozen=True, slots=True)
class HTFSwingRejection:
    candidate_ref: str
    decision_time: datetime
    reason_code: HTFSwingRejectReason
    observed_value: float | None
    threshold: float | None
    policy_version: str
    stage: str = "STRATEGY_HTF_SWING"

    def __post_init__(self) -> None:
        if not self.candidate_ref or not self.policy_version or not self.stage:
            raise ValueError("HTF rejection identity fields must not be empty")
        if self.decision_time.tzinfo is None or self.decision_time.utcoffset() != timedelta(0):
            raise ValueError("decision_time must use UTC")
        if self.observed_value is not None and not isfinite(self.observed_value):
            raise ValueError("observed_value must be finite when provided")
        if self.threshold is not None and not isfinite(self.threshold):
            raise ValueError("threshold must be finite when provided")


@dataclass(frozen=True, slots=True)
class HTFSignalProvenance:
    """Point-in-time sources used to annotate one accepted HTF candidate."""

    signal_id: str
    candidate_ref: str
    sweep_confirmed_at: datetime
    mss_confirmed_at: datetime
    entry_created_at: datetime
    daily_direction_at_sweep: MarketTrend | None
    daily_break_type_at_sweep: StructureBreakType | None
    daily_break_confirmed_at_sweep: datetime | None
    daily_direction_at_entry: MarketTrend | None
    daily_break_type_at_entry: StructureBreakType | None
    daily_break_confirmed_at_entry: datetime | None
    daily_trend_aligned_at_sweep: bool
    daily_trend_aligned_at_entry: bool
    daily_location_aligned_at_sweep: bool
    sweep_reclaim_ratio: float
    policy_version: str

    def __post_init__(self) -> None:
        if not self.signal_id or not self.candidate_ref or not self.policy_version:
            raise ValueError("provenance identity fields must not be empty")
        for name in (
            "sweep_confirmed_at",
            "mss_confirmed_at",
            "entry_created_at",
            "daily_break_confirmed_at_sweep",
            "daily_break_confirmed_at_entry",
        ):
            value = getattr(self, name)
            if value is not None and (
                value.tzinfo is None or value.utcoffset() != timedelta(0)
            ):
                raise ValueError(f"{name} must use UTC")
        if not self.sweep_confirmed_at < self.mss_confirmed_at < self.entry_created_at:
            raise ValueError("provenance event times must be strictly ordered")
        if not isfinite(self.sweep_reclaim_ratio) or self.sweep_reclaim_ratio < 0:
            raise ValueError("sweep_reclaim_ratio must be finite and non-negative")
        sweep_fields = (
            self.daily_direction_at_sweep,
            self.daily_break_type_at_sweep,
            self.daily_break_confirmed_at_sweep,
        )
        if not (all(value is None for value in sweep_fields) or all(value is not None for value in sweep_fields)):
            raise ValueError("Daily sweep-context fields must be present together")
        entry_fields = (
            self.daily_direction_at_entry,
            self.daily_break_type_at_entry,
            self.daily_break_confirmed_at_entry,
        )
        if not (all(value is None for value in entry_fields) or all(value is not None for value in entry_fields)):
            raise ValueError("Daily entry-context fields must be present together")
