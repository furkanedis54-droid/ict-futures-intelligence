from datetime import datetime, timezone

from core.domain import (
    NotificationAuthorization,
    NotificationDisposition,
    NotificationPhase,
    NotificationReason,
    OpportunityStage,
)
from engine.strategy import TwoStageNotificationPolicy


NOW = datetime(2026, 9, 20, tzinfo=timezone.utc)


def decide(stage, prior=(), ready=False, mutation=False):
    return TwoStageNotificationPolicy().decide(
        opportunity_id="opportunity-1", stage=stage, evaluated_at=NOW,
        prior_phases=prior, operational_ready=ready,
        telegram_mutation_enabled=mutation,
    )


def test_armed_projects_one_early_notice_without_entry_instruction() -> None:
    result = decide(OpportunityStage.ARMED)
    assert result.phase is NotificationPhase.EARLY
    assert result.disposition is NotificationDisposition.SHADOW_ONLY
    assert result.authorization is NotificationAuthorization.OPERATIONAL_GATE_CLOSED
    assert result.entry_instruction_allowed is False


def test_watchlist_then_armed_does_not_duplicate_early_phase() -> None:
    result = decide(OpportunityStage.ARMED, (NotificationPhase.EARLY,))
    assert result.disposition is NotificationDisposition.SUPPRESS
    assert result.reason_code is NotificationReason.DUPLICATE_PHASE


def test_actionable_is_the_only_entry_instruction_phase() -> None:
    result = decide(OpportunityStage.ACTIONABLE, (NotificationPhase.EARLY,))
    assert result.phase is NotificationPhase.ACTIONABLE
    assert result.entry_instruction_allowed is True
    assert result.disposition is NotificationDisposition.SHADOW_ONLY


def test_missed_after_early_is_do_not_chase_terminal_update() -> None:
    result = decide(OpportunityStage.MISSED, (NotificationPhase.EARLY,))
    assert result.phase is NotificationPhase.TERMINAL
    assert result.reason_code is NotificationReason.DO_NOT_CHASE_MISSED
    assert result.do_not_chase is True
    assert result.entry_instruction_allowed is False


def test_unannounced_terminal_state_is_audit_only() -> None:
    result = decide(OpportunityStage.EXPIRED)
    assert result.disposition is NotificationDisposition.SUPPRESS
    assert result.reason_code is NotificationReason.SILENT_TERMINAL_AUDIT_ONLY


def test_terminal_state_cannot_reopen() -> None:
    result = decide(OpportunityStage.ACTIONABLE, (NotificationPhase.TERMINAL,))
    assert result.disposition is NotificationDisposition.SUPPRESS
    assert result.reason_code is NotificationReason.TERMINAL_ALREADY_RECORDED


def test_prior_phases_accept_one_shot_iterables_without_losing_history() -> None:
    prior = (phase for phase in (NotificationPhase.EARLY,))
    result = decide(OpportunityStage.ARMED, prior)
    assert result.disposition is NotificationDisposition.SUPPRESS
    assert result.reason_code is NotificationReason.DUPLICATE_PHASE


def test_external_send_requires_both_gates() -> None:
    mutation_off = decide(OpportunityStage.ACTIONABLE, ready=True, mutation=False)
    authorized = decide(OpportunityStage.ACTIONABLE, ready=True, mutation=True)
    assert mutation_off.disposition is NotificationDisposition.SHADOW_ONLY
    assert mutation_off.authorization is NotificationAuthorization.TELEGRAM_MUTATION_DISABLED
    assert authorized.disposition is NotificationDisposition.SEND_EXTERNAL
    assert authorized.authorization is NotificationAuthorization.AUTHORIZED
