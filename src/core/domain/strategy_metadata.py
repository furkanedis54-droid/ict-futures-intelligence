"""Observation-only forward strategy metadata contract."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .participation import ParticipationObservation
from .pd_array_quality import PDArrayQualityObservation
from .playbook import PlaybookClassification


class StrategyMetadataQuality(str, Enum):
    LIVE = "LIVE"
    RECOVERED = "RECOVERED"


@dataclass(frozen=True, slots=True)
class StrategyMetadataObservation:
    cohort_id: str
    symbol: str
    observed_at: datetime
    quality: StrategyMetadataQuality
    playbook: PlaybookClassification
    pd_array: PDArrayQualityObservation
    participation: ParticipationObservation
    policy_version: str
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not self.cohort_id or not self.symbol or not self.policy_version:
            raise ValueError("strategy metadata identity fields must not be empty")
        if self.observed_at.tzinfo is None or self.observed_at.utcoffset() != timedelta(0):
            raise ValueError("observed_at must use UTC")
        if not isinstance(self.quality, StrategyMetadataQuality):
            raise TypeError("quality must be a StrategyMetadataQuality")
        if self.schema_version != 1:
            raise ValueError("unsupported strategy metadata schema_version")
        if self.playbook.signal_id != self.pd_array.base_signal_id:
            raise ValueError("playbook and PD-array base identities must agree")
        if self.pd_array.base_signal_id != self.participation.base_signal_id:
            raise ValueError("metadata base identities must agree")
        if (
            self.pd_array.confirmed_signal_id
            != self.participation.confirmed_signal_id
        ):
            raise ValueError("metadata confirmation identities must agree")
        if self.pd_array.observed_at != self.observed_at:
            raise ValueError("PD-array observation time must match metadata")
        if self.participation.observed_at != self.observed_at:
            raise ValueError("participation observation time must match metadata")

    @property
    def base_signal_id(self) -> str:
        return self.pd_array.base_signal_id

    @property
    def confirmation_signal_id(self) -> str:
        return self.pd_array.confirmed_signal_id
