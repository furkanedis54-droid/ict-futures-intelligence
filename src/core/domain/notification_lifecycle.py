"""Immutable contracts for two-stage opportunity notifications."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .opportunity import OpportunityStage


class NotificationPhase(str, Enum):
    EARLY = "EARLY"
    ACTIONABLE = "ACTIONABLE"
    TERMINAL = "TERMINAL"


class NotificationDisposition(str, Enum):
    SHADOW_ONLY = "SHADOW_ONLY"
    SEND_EXTERNAL = "SEND_EXTERNAL"
    SUPPRESS = "SUPPRESS"


class NotificationReason(str, Enum):
    OPPORTUNITY_DEVELOPING = "OPPORTUNITY_DEVELOPING"
    ENTRY_ACTIONABLE = "ENTRY_ACTIONABLE"
    DO_NOT_CHASE_MISSED = "DO_NOT_CHASE_MISSED"
    OPPORTUNITY_INVALIDATED = "OPPORTUNITY_INVALIDATED"
    OPPORTUNITY_EXPIRED = "OPPORTUNITY_EXPIRED"
    DUPLICATE_PHASE = "DUPLICATE_PHASE"
    TERMINAL_ALREADY_RECORDED = "TERMINAL_ALREADY_RECORDED"
    SILENT_TERMINAL_AUDIT_ONLY = "SILENT_TERMINAL_AUDIT_ONLY"


class NotificationAuthorization(str, Enum):
    AUTHORIZED = "AUTHORIZED"
    OPERATIONAL_GATE_CLOSED = "OPERATIONAL_GATE_CLOSED"
    TELEGRAM_MUTATION_DISABLED = "TELEGRAM_MUTATION_DISABLED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True, slots=True)
class LifecycleNotificationDecision:
    opportunity_id: str
    stage: OpportunityStage
    phase: NotificationPhase
    disposition: NotificationDisposition
    reason_code: NotificationReason
    authorization: NotificationAuthorization
    evaluated_at: datetime
    entry_instruction_allowed: bool
    do_not_chase: bool
    policy_version: str

    def __post_init__(self) -> None:
        if not self.opportunity_id or not self.policy_version:
            raise ValueError("notification decision identity must not be empty")
        if self.evaluated_at.tzinfo is None or self.evaluated_at.utcoffset() != timedelta(0):
            raise ValueError("evaluated_at must use UTC")
        if self.entry_instruction_allowed != (
            self.stage is OpportunityStage.ACTIONABLE
            and self.disposition is not NotificationDisposition.SUPPRESS
        ):
            raise ValueError("only a non-suppressed ACTIONABLE decision may instruct entry")
        if self.do_not_chase != (self.stage is OpportunityStage.MISSED):
            raise ValueError("do_not_chase must exactly identify MISSED")
        if self.disposition is NotificationDisposition.SUPPRESS:
            if self.authorization is not NotificationAuthorization.NOT_APPLICABLE:
                raise ValueError("suppressed decisions have no delivery authorization")
        elif self.disposition is NotificationDisposition.SEND_EXTERNAL:
            if self.authorization is not NotificationAuthorization.AUTHORIZED:
                raise ValueError("external send requires authorization")
        elif self.authorization is NotificationAuthorization.AUTHORIZED:
            raise ValueError("shadow projection cannot claim external authorization")
