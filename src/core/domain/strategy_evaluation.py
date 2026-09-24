"""Observation-only proof that the frozen HTF strategy pipeline was visited."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum


class StrategyEvaluationQuality(str, Enum):
    LIVE = "LIVE"
    RECOVERED = "RECOVERED"


class StrategyEvaluationStatus(str, Enum):
    EVALUATED = "EVALUATED"
    PREFILTER_NO_NEW_FVG = "PREFILTER_NO_NEW_FVG"
    SOURCE_NOT_READY = "SOURCE_NOT_READY"
    PIPELINE_ERROR = "PIPELINE_ERROR"


@dataclass(frozen=True, slots=True)
class StrategyEvaluationObservation:
    cohort_id: str
    symbol: str
    timeframe: str
    event_time: datetime
    available_at: datetime
    observed_at: datetime
    quality: StrategyEvaluationQuality
    status: StrategyEvaluationStatus
    reason_code: str
    active_candidate_count: int
    new_entry_gap_count: int
    generated_signal_count: int
    strategy_policy_version: str
    policy_version: str
    error_type: str | None = None
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not all((
            self.cohort_id, self.symbol, self.timeframe, self.reason_code,
            self.strategy_policy_version, self.policy_version,
        )):
            raise ValueError("strategy evaluation identity must not be empty")
        for name in ("event_time", "available_at", "observed_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() != timedelta(0):
                raise ValueError(f"{name} must use UTC")
        if self.available_at <= self.event_time:
            raise ValueError("available_at must be after event_time")
        if self.observed_at < self.available_at:
            raise ValueError("observed_at must not predate availability")
        if not isinstance(self.quality, StrategyEvaluationQuality):
            raise TypeError("quality must be a StrategyEvaluationQuality")
        if not isinstance(self.status, StrategyEvaluationStatus):
            raise TypeError("status must be a StrategyEvaluationStatus")
        counts = (
            self.active_candidate_count,
            self.new_entry_gap_count,
            self.generated_signal_count,
        )
        if any(not isinstance(value, int) or value < 0 for value in counts):
            raise ValueError("strategy evaluation counts must be non-negative integers")
        if self.status is StrategyEvaluationStatus.PIPELINE_ERROR:
            if not self.error_type:
                raise ValueError("pipeline errors require error_type")
        elif self.error_type is not None:
            raise ValueError("non-error strategy evaluations cannot carry error_type")
        if self.schema_version != 1:
            raise ValueError("unsupported strategy evaluation schema version")

    @property
    def observation_id(self) -> str:
        return (
            f"{self.cohort_id}:{self.symbol}:{self.timeframe}:"
            f"{self.event_time.isoformat()}:{self.policy_version}"
        )
