from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from adapters.off_host_dead_man import (
    DeadManPolicy,
    ReceiverState,
    acknowledge_recovery,
    build_payload,
    canonical_payload_bytes,
    evaluate_silence,
    ingest_delivery,
    sign_payload,
    verify_envelope,
)


UTC = timezone.utc
SECRET = b"a-secure-test-only-key-material!!"
START = datetime(2026, 9, 28, 18, tzinfo=UTC)


def _policy() -> DeadManPolicy:
    return DeadManPolicy(180, 120, 30, 2)


def _envelope(sequence: int, at: datetime, status: str = "HEALTHY") -> dict:
    payload = build_payload(
        emitter_id="primary",
        collector_group="FORWARD_SHADOW",
        sequence=sequence,
        emitted_at=at,
        source_observed_at=at - timedelta(seconds=1),
        source_status=status,
        evidence_sha256="a" * 64,
    )
    return sign_payload(payload, key_id="key-1", secret=SECRET)


def _ingest(state: ReceiverState, sequence: int, at: datetime) -> ReceiverState:
    return ingest_delivery(
        state,
        _envelope(sequence, at),
        secret=SECRET,
        expected_key_id="key-1",
        expected_collector_group="FORWARD_SHADOW",
        received_at=at,
        policy=_policy(),
    )


def test_canonical_signature_verifies_and_carries_no_order_authority() -> None:
    envelope = _envelope(7, START)
    verified = verify_envelope(
        envelope,
        secret=SECRET,
        expected_key_id="key-1",
        expected_emitter_id="primary",
        expected_collector_group="FORWARD_SHADOW",
        received_at=START + timedelta(seconds=10),
        policy=_policy(),
    )
    assert verified["sequence"] == 7
    assert verified["real_order_submission"] is False
    assert b"real_order_submission" in canonical_payload_bytes(verified)


def test_tampering_wrong_identity_stale_and_future_payloads_fail_closed() -> None:
    envelope = _envelope(1, START)
    envelope["payload"]["source_status"] = "UNSAFE"
    with pytest.raises(ValueError, match="invalid signature"):
        verify_envelope(
            envelope,
            secret=SECRET,
            expected_key_id="key-1",
            expected_emitter_id="primary",
            expected_collector_group="FORWARD_SHADOW",
            received_at=START,
            policy=_policy(),
        )

    with pytest.raises(ValueError, match="stale"):
        verify_envelope(
            _envelope(2, START),
            secret=SECRET,
            expected_key_id="key-1",
            expected_emitter_id="primary",
            expected_collector_group="FORWARD_SHADOW",
            received_at=START + timedelta(seconds=121),
            policy=_policy(),
        )
    with pytest.raises(ValueError, match="future"):
        verify_envelope(
            _envelope(3, START + timedelta(seconds=31)),
            secret=SECRET,
            expected_key_id="key-1",
            expected_emitter_id="primary",
            expected_collector_group="FORWARD_SHADOW",
            received_at=START,
            policy=_policy(),
        )


def test_payload_rejects_extra_fields_and_any_order_authority() -> None:
    envelope = _envelope(1, START)
    payload = envelope["payload"]
    with pytest.raises(ValueError, match="fields"):
        canonical_payload_bytes({**payload, "database_path": "secret"})
    with pytest.raises(ValueError, match="order authority"):
        canonical_payload_bytes({**payload, "real_order_submission": True})
    with pytest.raises(ValueError, match="sequence"):
        canonical_payload_bytes({**payload, "sequence": 1.0})


def test_receiver_rejects_replay_and_out_of_order_sequence() -> None:
    state = _ingest(ReceiverState(emitter_id="primary"), 5, START)
    assert state.status == "HEALTHY"
    for sequence in (5, 4):
        with pytest.raises(ValueError, match="replayed or out-of-order"):
            _ingest(state, sequence, START + timedelta(seconds=60))


def test_silence_incident_is_deduplicated_and_recovery_requires_ack() -> None:
    state = _ingest(ReceiverState(emitter_id="primary"), 1, START)
    state = evaluate_silence(
        state, now=START + timedelta(seconds=181), policy=_policy()
    )
    assert state.status == "INCIDENT_OPEN"
    incident_id = state.open_incident_id
    repeated = evaluate_silence(
        state, now=START + timedelta(seconds=300), policy=_policy()
    )
    assert repeated.open_incident_id == incident_id

    state = _ingest(state, 2, START + timedelta(seconds=182))
    assert state.status == "INCIDENT_OPEN"
    state = _ingest(state, 3, START + timedelta(seconds=242))
    assert state.status == "RECOVERY_PENDING_ACK"
    with pytest.raises(ValueError, match="does not match"):
        acknowledge_recovery(state, incident_id="wrong")
    state = acknowledge_recovery(state, incident_id=incident_id or "")
    assert state.status == "HEALTHY"
    assert state.open_incident_id is None


def test_degraded_source_is_not_misreported_as_healthy() -> None:
    state = ingest_delivery(
        ReceiverState(emitter_id="primary"),
        _envelope(1, START, "DEGRADED"),
        secret=SECRET,
        expected_key_id="key-1",
        expected_collector_group="FORWARD_SHADOW",
        received_at=START,
        policy=_policy(),
    )
    assert state.status == "SOURCE_DEGRADED"
    assert state.last_source_status == "DEGRADED"


def test_checked_in_policy_is_unprovisioned_secret_free_and_has_no_authority() -> None:
    root = Path(__file__).resolve().parents[2]
    config = json.loads(
        (root / "configs/operations/off_host_dead_man_v1.json").read_text(
            encoding="utf-8"
        )
    )
    assert config["deployment_status"] == "UNPROVISIONED"
    assert config["endpoint"] is None
    assert config["key_id"] is None
    assert config["secret_reference"] is None
    assert config["changes_strategy_decisions"] is False
    assert config["changes_restart_decisions"] is False
    assert config["paper_orders"] is False
    assert config["real_order_submission"] is False
