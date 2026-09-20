"""Immutable opportunity-delivery lifecycle contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite


class OpportunityStage(str, Enum):
    WATCHLIST = "WATCHLIST"
    ARMED = "ARMED"
    ACTIONABLE = "ACTIONABLE"
    MISSED = "MISSED"
    INVALIDATED = "INVALIDATED"
    EXPIRED = "EXPIRED"


class OpportunityReason(str, Enum):
    CONTEXT_FORMING = "CONTEXT_FORMING"
    WAITING_FOR_RETRACE = "WAITING_FOR_RETRACE"
    ENTRY_ACTIONABLE = "ENTRY_ACTIONABLE"
    ENTRY_TOUCHED_BEFORE_ASSESSMENT = "ENTRY_TOUCHED_BEFORE_ASSESSMENT"
    STRUCTURAL_INVALIDATION_TOUCHED = "STRUCTURAL_INVALIDATION_TOUCHED"
    VALIDITY_WINDOW_EXPIRED = "VALIDITY_WINDOW_EXPIRED"


def _require_utc(value: datetime, field_name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must be timezone-aware")
    if value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class OpportunityAssessment:
    signal_id: str
    stage: OpportunityStage
    reason_code: OpportunityReason
    evaluated_at: datetime
    current_price: float
    entry_distance_r: float
    valid_until: datetime
    entry_touched_at: datetime | None
    policy_version: str

    def __post_init__(self) -> None:
        if not self.signal_id or not self.policy_version:
            raise ValueError("opportunity identity fields must not be empty")
        if not isinstance(self.stage, OpportunityStage):
            raise TypeError("stage must be an OpportunityStage")
        if not isinstance(self.reason_code, OpportunityReason):
            raise TypeError("reason_code must be an OpportunityReason")
        _require_utc(self.evaluated_at, "evaluated_at")
        _require_utc(self.valid_until, "valid_until")
        if self.entry_touched_at is not None:
            _require_utc(self.entry_touched_at, "entry_touched_at")
            if self.entry_touched_at > self.evaluated_at:
                raise ValueError("entry_touched_at cannot be in the future")
        if not isfinite(self.current_price) or self.current_price <= 0:
            raise ValueError("current_price must be finite and positive")
        if not isfinite(self.entry_distance_r):
            raise ValueError("entry_distance_r must be finite")
