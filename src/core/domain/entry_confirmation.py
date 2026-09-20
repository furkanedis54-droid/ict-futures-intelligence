"""Immutable result of causal retrace-and-rejection confirmation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .signal import TradeSignal


class EntryConfirmationStatus(str, Enum):
    PENDING_UNTOUCHED = "PENDING_UNTOUCHED"
    PENDING_AFTER_TOUCH = "PENDING_AFTER_TOUCH"
    CONFIRMED = "CONFIRMED"
    EXPIRED_UNTOUCHED = "EXPIRED_UNTOUCHED"
    TOUCHED_WITHOUT_REJECTION = "TOUCHED_WITHOUT_REJECTION"
    STRUCTURALLY_INVALIDATED = "STRUCTURALLY_INVALIDATED"
    CONFIRMATION_GEOMETRY_INVALID = "CONFIRMATION_GEOMETRY_INVALID"
    CONFIRMATION_RR_BELOW_MINIMUM = "CONFIRMATION_RR_BELOW_MINIMUM"


@dataclass(frozen=True, slots=True)
class EntryConfirmationResult:
    base_signal_id: str
    status: EntryConfirmationStatus
    decision_time: datetime
    entry_touched_at: datetime | None
    confirmed_signal: TradeSignal | None
    policy_version: str

    def __post_init__(self) -> None:
        if not self.base_signal_id or not self.policy_version:
            raise ValueError("confirmation identity fields must not be empty")
        if self.decision_time.tzinfo is None or self.decision_time.utcoffset() != timedelta(0):
            raise ValueError("decision_time must use UTC")
        if self.entry_touched_at is not None and (
            self.entry_touched_at.tzinfo is None
            or self.entry_touched_at.utcoffset() != timedelta(0)
        ):
            raise ValueError("entry_touched_at must use UTC")
        confirmed = self.status is EntryConfirmationStatus.CONFIRMED
        if confirmed != (self.confirmed_signal is not None):
            raise ValueError("only CONFIRMED results may contain a signal")
