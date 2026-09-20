"""Immutable diagnostic contracts for lower-timeframe entry-path audits."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite


class IntrabarOutcome(str, Enum):
    NO_FILL = "NO_FILL"
    ENTRY_BAR_STOP_AMBIGUITY = "ENTRY_BAR_STOP_AMBIGUITY"
    STOP_LOSS = "STOP_LOSS"
    STRUCTURAL_TARGET = "STRUCTURAL_TARGET"
    END_OF_DATA = "END_OF_DATA"


class StopPathClass(str, Enum):
    NO_FILL = "NO_FILL"
    UNRESOLVED_INTRAMINUTE = "UNRESOLVED_INTRAMINUTE"
    FAST_STOP_NO_MFE = "FAST_STOP_NO_MFE"
    STOP_AFTER_LOW_MFE = "STOP_AFTER_LOW_MFE"
    STOP_AFTER_USEFUL_MFE = "STOP_AFTER_USEFUL_MFE"
    TARGET_REACHED = "TARGET_REACHED"
    END_OF_DATA = "END_OF_DATA"


def _require_utc(value: datetime | None, field_name: str) -> None:
    if value is None:
        return
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class EntryPathAudit:
    signal_id: str
    decision_time: datetime
    entry_time: datetime | None
    exit_time: datetime | None
    outcome: IntrabarOutcome
    path_class: StopPathClass
    mfe_r: float
    mae_r: float
    pre_exit_mfe_r: float
    minutes_to_entry: int | None
    minutes_to_exit: int | None
    stop_distance: float
    median_prior_1m_range: float | None
    stop_to_noise_ratio: float | None
    target_seen_before_entry: bool
    one_minute_bars_observed: int

    def __post_init__(self) -> None:
        if not self.signal_id:
            raise ValueError("signal_id must not be empty")
        _require_utc(self.decision_time, "decision_time")
        _require_utc(self.entry_time, "entry_time")
        _require_utc(self.exit_time, "exit_time")
        if self.entry_time is not None and self.entry_time <= self.decision_time:
            raise ValueError("entry_time must follow decision_time")
        if (
            self.entry_time is not None
            and self.exit_time is not None
            and self.exit_time < self.entry_time
        ):
            raise ValueError("exit_time cannot precede entry_time")
        values = (self.mfe_r, self.mae_r, self.pre_exit_mfe_r, self.stop_distance)
        if any(not isfinite(value) or value < 0 for value in values):
            raise ValueError("path measurements must be finite and non-negative")
        if self.median_prior_1m_range is not None and (
            not isfinite(self.median_prior_1m_range)
            or self.median_prior_1m_range < 0
        ):
            raise ValueError("median prior range must be finite and non-negative")
        if self.stop_to_noise_ratio is not None and (
            not isfinite(self.stop_to_noise_ratio)
            or self.stop_to_noise_ratio < 0
        ):
            raise ValueError("stop-to-noise ratio must be finite and non-negative")
        for name, value in (
            ("minutes_to_entry", self.minutes_to_entry),
            ("minutes_to_exit", self.minutes_to_exit),
        ):
            if value is not None and value < 0:
                raise ValueError(f"{name} cannot be negative")
        if self.one_minute_bars_observed < 0:
            raise ValueError("one_minute_bars_observed cannot be negative")
