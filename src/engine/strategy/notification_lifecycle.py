"""Pure idempotent projection of opportunity stages into notification phases."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable

from core.domain import (
    LifecycleNotificationDecision,
    NotificationAuthorization,
    NotificationDisposition,
    NotificationPhase,
    NotificationReason,
    OpportunityStage,
)


class TwoStageNotificationPolicy:
    POLICY_VERSION = "two-stage-notification-shadow-v1"

    def __init__(self, policy_version: str = POLICY_VERSION) -> None:
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.policy_version = policy_version

    def decide(
        self,
        *,
        opportunity_id: str,
        stage: OpportunityStage,
        evaluated_at: datetime,
        prior_phases: Iterable[NotificationPhase] = (),
        operational_ready: bool,
        telegram_mutation_enabled: bool,
    ) -> LifecycleNotificationDecision:
        if not opportunity_id:
            raise ValueError("opportunity_id must not be empty")
        if not isinstance(stage, OpportunityStage):
            raise TypeError("stage must be an OpportunityStage")
        recorded_phases = tuple(prior_phases)
        if any(not isinstance(item, NotificationPhase) for item in recorded_phases):
            raise TypeError("prior_phases must contain NotificationPhase values")

        phase, reason = self._projection(stage)
        prior = set(recorded_phases)
        if NotificationPhase.TERMINAL in prior:
            disposition = NotificationDisposition.SUPPRESS
            reason = NotificationReason.TERMINAL_ALREADY_RECORDED
            authorization = NotificationAuthorization.NOT_APPLICABLE
        elif phase in prior:
            disposition = NotificationDisposition.SUPPRESS
            reason = NotificationReason.DUPLICATE_PHASE
            authorization = NotificationAuthorization.NOT_APPLICABLE
        elif phase is NotificationPhase.TERMINAL and not prior.intersection(
            {NotificationPhase.EARLY, NotificationPhase.ACTIONABLE}
        ):
            disposition = NotificationDisposition.SUPPRESS
            reason = NotificationReason.SILENT_TERMINAL_AUDIT_ONLY
            authorization = NotificationAuthorization.NOT_APPLICABLE
        elif not operational_ready:
            disposition = NotificationDisposition.SHADOW_ONLY
            authorization = NotificationAuthorization.OPERATIONAL_GATE_CLOSED
        elif not telegram_mutation_enabled:
            disposition = NotificationDisposition.SHADOW_ONLY
            authorization = NotificationAuthorization.TELEGRAM_MUTATION_DISABLED
        else:
            disposition = NotificationDisposition.SEND_EXTERNAL
            authorization = NotificationAuthorization.AUTHORIZED

        return LifecycleNotificationDecision(
            opportunity_id=opportunity_id,
            stage=stage,
            phase=phase,
            disposition=disposition,
            reason_code=reason,
            authorization=authorization,
            evaluated_at=evaluated_at,
            entry_instruction_allowed=(
                stage is OpportunityStage.ACTIONABLE
                and disposition is not NotificationDisposition.SUPPRESS
            ),
            do_not_chase=stage is OpportunityStage.MISSED,
            policy_version=self.policy_version,
        )

    @staticmethod
    def _projection(
        stage: OpportunityStage,
    ) -> tuple[NotificationPhase, NotificationReason]:
        if stage in {OpportunityStage.WATCHLIST, OpportunityStage.ARMED}:
            return NotificationPhase.EARLY, NotificationReason.OPPORTUNITY_DEVELOPING
        if stage is OpportunityStage.ACTIONABLE:
            return NotificationPhase.ACTIONABLE, NotificationReason.ENTRY_ACTIONABLE
        if stage is OpportunityStage.MISSED:
            return NotificationPhase.TERMINAL, NotificationReason.DO_NOT_CHASE_MISSED
        if stage is OpportunityStage.INVALIDATED:
            return NotificationPhase.TERMINAL, NotificationReason.OPPORTUNITY_INVALIDATED
        if stage is OpportunityStage.EXPIRED:
            return NotificationPhase.TERMINAL, NotificationReason.OPPORTUNITY_EXPIRED
        raise ValueError(f"unsupported opportunity stage: {stage}")
