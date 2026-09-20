from dataclasses import replace
from datetime import datetime, timedelta, timezone

from core.domain import (
    ReconciliationDisposition,
    ReconciliationReason,
    VenueOrderStatus,
    VenueOrderUpdate,
    VenueUpdateSource,
)
from execution import VenueOrderReconciler
from scripts.run_venue_reconciliation_contract import run


START = datetime(2026, 9, 21, tzinfo=timezone.utc)


def update(
    sequence: int,
    status: VenueOrderStatus,
    cumulative: float = 0.0,
    *,
    source: VenueUpdateSource = VenueUpdateSource.STREAM,
    event_id: str | None = None,
) -> VenueOrderUpdate:
    return VenueOrderUpdate(
        event_id=event_id or f"event-{sequence}",
        client_order_id="client-1",
        venue_order_id="venue-1",
        venue_sequence=sequence,
        status=status,
        requested_quantity=10.0,
        cumulative_filled_quantity=cumulative,
        average_fill_price=100.0 if cumulative else None,
        venue_event_at=START + timedelta(seconds=sequence),
        received_at=START + timedelta(seconds=sequence, milliseconds=10),
        source=source,
    )


def test_ack_partial_cancel_lifecycle_is_monotonic() -> None:
    reconciler = VenueOrderReconciler()
    state = reconciler.submitted("client-1", 10.0, START)

    ack = reconciler.apply(state, update(1, VenueOrderStatus.ACKNOWLEDGED))
    partial = reconciler.apply(
        ack.state, update(2, VenueOrderStatus.PARTIALLY_FILLED, 4.0)
    )
    canceled = reconciler.apply(
        partial.state, update(3, VenueOrderStatus.CANCELED, 4.0)
    )

    assert ack.disposition is ReconciliationDisposition.APPLIED
    assert partial.state.cumulative_filled_quantity == 4.0
    assert canceled.state.status is VenueOrderStatus.CANCELED
    assert canceled.state.last_venue_sequence == 3
    assert canceled.resubmit_allowed is False


def test_duplicate_event_is_suppressed_idempotently() -> None:
    reconciler = VenueOrderReconciler()
    state = reconciler.submitted("client-1", 10.0, START)
    item = update(1, VenueOrderStatus.ACKNOWLEDGED)
    applied = reconciler.apply(state, item)
    duplicate = reconciler.apply(applied.state, item)

    assert duplicate.disposition is ReconciliationDisposition.SUPPRESSED
    assert duplicate.reason_code is ReconciliationReason.DUPLICATE_EVENT
    assert duplicate.state == applied.state


def test_out_of_order_gap_requires_query_and_snapshot_can_recover() -> None:
    reconciler = VenueOrderReconciler()
    state = reconciler.apply(
        reconciler.submitted("client-1", 10.0, START),
        update(1, VenueOrderStatus.ACKNOWLEDGED),
    ).state

    gap = reconciler.apply(state, update(3, VenueOrderStatus.CANCELED, 4.0))
    snapshot = reconciler.apply(
        state,
        update(
            3,
            VenueOrderStatus.CANCELED,
            4.0,
            source=VenueUpdateSource.SNAPSHOT,
            event_id="snapshot-3",
        ),
    )

    assert gap.disposition is ReconciliationDisposition.QUERY_REQUIRED
    assert gap.reason_code is ReconciliationReason.SEQUENCE_GAP
    assert gap.state == state
    assert snapshot.disposition is ReconciliationDisposition.APPLIED
    assert snapshot.reason_code is ReconciliationReason.SNAPSHOT_GAP_RECOVERED
    assert snapshot.state.status is VenueOrderStatus.CANCELED


def test_terminal_order_cannot_reopen() -> None:
    reconciler = VenueOrderReconciler()
    state = reconciler.submitted("client-1", 10.0, START)
    state = reconciler.apply(
        state, update(1, VenueOrderStatus.ACKNOWLEDGED)
    ).state
    state = reconciler.apply(
        state, update(2, VenueOrderStatus.FILLED, 10.0)
    ).state

    reopened = reconciler.apply(
        state, update(3, VenueOrderStatus.ACKNOWLEDGED)
    )
    assert reopened.disposition is ReconciliationDisposition.CONFLICT
    assert reopened.reason_code is ReconciliationReason.INVALID_TRANSITION
    assert reopened.state.status is VenueOrderStatus.FILLED


def test_ack_timeout_requires_query_and_never_blind_resubmission() -> None:
    reconciler = VenueOrderReconciler(acknowledgement_timeout=timedelta(seconds=5))
    state = reconciler.submitted("client-1", 10.0, START)

    timed_out = reconciler.check_acknowledgement_timeout(
        state, START + timedelta(seconds=5)
    )

    assert timed_out.disposition is ReconciliationDisposition.QUERY_REQUIRED
    assert timed_out.reason_code is ReconciliationReason.ACK_TIMEOUT_QUERY_ONLY
    assert timed_out.state.status is VenueOrderStatus.UNKNOWN
    assert timed_out.resubmit_allowed is False


def test_fill_regression_and_identity_change_are_conflicts() -> None:
    reconciler = VenueOrderReconciler()
    state = reconciler.submitted("client-1", 10.0, START)
    state = reconciler.apply(
        state, update(1, VenueOrderStatus.ACKNOWLEDGED)
    ).state
    state = reconciler.apply(
        state, update(2, VenueOrderStatus.PARTIALLY_FILLED, 5.0)
    ).state

    regression = reconciler.apply(
        state, update(3, VenueOrderStatus.PARTIALLY_FILLED, 4.0)
    )
    identity = reconciler.apply(
        state,
        replace(
            update(3, VenueOrderStatus.CANCELED, 5.0),
            venue_order_id="venue-other",
        ),
    )

    assert regression.reason_code is ReconciliationReason.FILL_REGRESSION
    assert identity.reason_code is ReconciliationReason.IDENTITY_MISMATCH


def test_exp0031_contract_audit_has_no_external_authority() -> None:
    report = run({
        "experiment_id": "EXP-0031",
        "acknowledgement_timeout_seconds": 5,
        "policy_version": "venue-order-reconciliation-v1",
    })

    assert report["status"] == "CONTRACT_READY_AWAITING_DEMO_AUTHORIZATION"
    assert all(report["checks"].values())
    assert report["external_requests"] == 0
    assert report["orders_submitted"] == 0
    assert report["blind_resubmissions"] == 0
    assert report["demo_activation_gate_passed"] is False
    assert report["active_trading_authority_changed"] is False
