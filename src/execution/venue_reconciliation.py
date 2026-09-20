"""Pure, deterministic order-state reconciliation for a future demo adapter."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from math import isclose

from core.domain import (
    ReconciliationDisposition,
    ReconciliationReason,
    VenueOrderState,
    VenueOrderStatus,
    VenueOrderUpdate,
    VenueReconciliationDecision,
    VenueUpdateSource,
)


TERMINAL = {
    VenueOrderStatus.FILLED,
    VenueOrderStatus.CANCELED,
    VenueOrderStatus.REJECTED,
    VenueOrderStatus.EXPIRED,
}

ALLOWED = {
    VenueOrderStatus.SUBMITTED: {
        VenueOrderStatus.ACKNOWLEDGED,
        VenueOrderStatus.REJECTED,
    },
    VenueOrderStatus.UNKNOWN: {
        VenueOrderStatus.ACKNOWLEDGED,
        VenueOrderStatus.PARTIALLY_FILLED,
        VenueOrderStatus.FILLED,
        VenueOrderStatus.CANCELED,
        VenueOrderStatus.REJECTED,
        VenueOrderStatus.EXPIRED,
    },
    VenueOrderStatus.ACKNOWLEDGED: {
        VenueOrderStatus.PARTIALLY_FILLED,
        VenueOrderStatus.FILLED,
        VenueOrderStatus.CANCELED,
        VenueOrderStatus.REJECTED,
        VenueOrderStatus.EXPIRED,
    },
    VenueOrderStatus.PARTIALLY_FILLED: {
        VenueOrderStatus.PARTIALLY_FILLED,
        VenueOrderStatus.FILLED,
        VenueOrderStatus.CANCELED,
        VenueOrderStatus.EXPIRED,
    },
    VenueOrderStatus.FILLED: set(),
    VenueOrderStatus.CANCELED: set(),
    VenueOrderStatus.REJECTED: set(),
    VenueOrderStatus.EXPIRED: set(),
}


class VenueOrderReconciler:
    def __init__(
        self,
        acknowledgement_timeout: timedelta = timedelta(seconds=5),
        policy_version: str = "venue-order-reconciliation-v1",
    ) -> None:
        if acknowledgement_timeout <= timedelta(0):
            raise ValueError("acknowledgement_timeout must be positive")
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.acknowledgement_timeout = acknowledgement_timeout
        self.policy_version = policy_version

    def submitted(
        self,
        client_order_id: str,
        requested_quantity: float,
        submitted_at: datetime,
    ) -> VenueOrderState:
        return VenueOrderState(
            client_order_id=client_order_id,
            venue_order_id=None,
            requested_quantity=requested_quantity,
            status=VenueOrderStatus.SUBMITTED,
            cumulative_filled_quantity=0.0,
            average_fill_price=None,
            last_venue_sequence=0,
            seen_event_ids=(),
            submitted_at=submitted_at,
            updated_at=submitted_at,
            policy_version=self.policy_version,
        )

    def apply(
        self,
        state: VenueOrderState,
        update: VenueOrderUpdate,
    ) -> VenueReconciliationDecision:
        if (
            update.client_order_id != state.client_order_id
            or not isclose(
                update.requested_quantity,
                state.requested_quantity,
                rel_tol=1e-12,
                abs_tol=1e-12,
            )
        ):
            return self._decision(
                ReconciliationDisposition.CONFLICT,
                ReconciliationReason.IDENTITY_MISMATCH,
                state,
            )
        if update.event_id in state.seen_event_ids:
            return self._decision(
                ReconciliationDisposition.SUPPRESSED,
                ReconciliationReason.DUPLICATE_EVENT,
                state,
            )
        if update.venue_sequence < state.last_venue_sequence:
            return self._decision(
                ReconciliationDisposition.SUPPRESSED,
                ReconciliationReason.STALE_SEQUENCE,
                state,
            )
        if update.venue_sequence == state.last_venue_sequence:
            return self._decision(
                ReconciliationDisposition.CONFLICT,
                ReconciliationReason.SEQUENCE_CONFLICT,
                state,
            )
        expected = state.last_venue_sequence + 1
        if (
            update.venue_sequence != expected
            and update.source is not VenueUpdateSource.SNAPSHOT
        ):
            return self._decision(
                ReconciliationDisposition.QUERY_REQUIRED,
                ReconciliationReason.SEQUENCE_GAP,
                state,
            )
        snapshot_recovery = update.source is VenueUpdateSource.SNAPSHOT
        if not snapshot_recovery and update.status not in ALLOWED[state.status]:
            return self._decision(
                ReconciliationDisposition.CONFLICT,
                ReconciliationReason.INVALID_TRANSITION,
                state,
            )
        if update.cumulative_filled_quantity < state.cumulative_filled_quantity:
            return self._decision(
                ReconciliationDisposition.CONFLICT,
                ReconciliationReason.FILL_REGRESSION,
                state,
            )
        if snapshot_recovery and state.status in TERMINAL and update.status != state.status:
            return self._decision(
                ReconciliationDisposition.CONFLICT,
                ReconciliationReason.INVALID_TRANSITION,
                state,
            )
        venue_order_id = state.venue_order_id or update.venue_order_id
        if (
            state.venue_order_id
            and update.venue_order_id
            and state.venue_order_id != update.venue_order_id
        ):
            return self._decision(
                ReconciliationDisposition.CONFLICT,
                ReconciliationReason.IDENTITY_MISMATCH,
                state,
            )
        next_state = replace(
            state,
            venue_order_id=venue_order_id,
            status=update.status,
            cumulative_filled_quantity=update.cumulative_filled_quantity,
            average_fill_price=update.average_fill_price,
            last_venue_sequence=update.venue_sequence,
            seen_event_ids=state.seen_event_ids + (update.event_id,),
            updated_at=max(state.updated_at, update.received_at),
        )
        return self._decision(
            ReconciliationDisposition.APPLIED,
            (
                ReconciliationReason.SNAPSHOT_GAP_RECOVERED
                if snapshot_recovery
                else ReconciliationReason.VENUE_UPDATE_APPLIED
            ),
            next_state,
        )

    def check_acknowledgement_timeout(
        self,
        state: VenueOrderState,
        evaluated_at: datetime,
    ) -> VenueReconciliationDecision:
        if evaluated_at.tzinfo is None or evaluated_at.utcoffset() != timedelta(0):
            raise ValueError("evaluated_at must use UTC")
        if (
            state.status is not VenueOrderStatus.SUBMITTED
            or evaluated_at < state.submitted_at + self.acknowledgement_timeout
        ):
            return self._decision(
                ReconciliationDisposition.SUPPRESSED,
                ReconciliationReason.STALE_SEQUENCE,
                state,
            )
        unknown = replace(
            state,
            status=VenueOrderStatus.UNKNOWN,
            updated_at=max(state.updated_at, evaluated_at),
        )
        return self._decision(
            ReconciliationDisposition.QUERY_REQUIRED,
            ReconciliationReason.ACK_TIMEOUT_QUERY_ONLY,
            unknown,
        )

    @staticmethod
    def _decision(disposition, reason, state) -> VenueReconciliationDecision:
        return VenueReconciliationDecision(
            disposition=disposition,
            reason_code=reason,
            state=state,
            resubmit_allowed=False,
        )
