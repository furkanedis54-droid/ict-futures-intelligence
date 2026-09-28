"""Provider-neutral, side-effect-free off-host dead-man contract primitives.

This module deliberately performs no network I/O and reads no credentials.  It
defines the small signed message and receiver state machine that a separately
approved off-host deployment may use later.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import hashlib
import hmac
import json
import re
from typing import Any, Mapping


CONTRACT_VERSION = "off-host-dead-man-v1"
ALGORITHM = "HMAC-SHA256"
PAYLOAD_FIELDS = frozenset({
    "schema_version",
    "contract_version",
    "emitter_id",
    "collector_group",
    "sequence",
    "emitted_at",
    "source_observed_at",
    "source_status",
    "evidence_sha256",
    "real_order_submission",
})
ENVELOPE_FIELDS = frozenset({"payload", "key_id", "algorithm", "signature"})
SOURCE_STATUSES = frozenset({"HEALTHY", "DEGRADED", "UNSAFE"})
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _utc(value: str | datetime) -> datetime:
    parsed = (
        value
        if isinstance(value, datetime)
        else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    )
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("timestamp must include a UTC offset")
    return parsed.astimezone(timezone.utc)


def _timestamp(value: datetime) -> str:
    return _utc(value).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class DeadManPolicy:
    maximum_silence_seconds: int
    maximum_payload_age_seconds: int
    maximum_future_skew_seconds: int
    recovery_consecutive_deliveries: int

    def __post_init__(self) -> None:
        if self.maximum_silence_seconds <= 0:
            raise ValueError("maximum_silence_seconds must be positive")
        if self.maximum_payload_age_seconds <= 0:
            raise ValueError("maximum_payload_age_seconds must be positive")
        if self.maximum_future_skew_seconds < 0:
            raise ValueError("maximum_future_skew_seconds cannot be negative")
        if self.recovery_consecutive_deliveries <= 0:
            raise ValueError("recovery_consecutive_deliveries must be positive")


@dataclass(frozen=True)
class ReceiverState:
    emitter_id: str
    status: str = "AWAITING_FIRST_DELIVERY"
    last_sequence: int | None = None
    last_received_at: datetime | None = None
    open_incident_id: str | None = None
    recovery_delivery_count: int = 0
    last_source_status: str | None = None


def build_payload(
    *,
    emitter_id: str,
    collector_group: str,
    sequence: int,
    emitted_at: datetime,
    source_observed_at: datetime,
    source_status: str,
    evidence_sha256: str,
) -> dict[str, Any]:
    """Build the deliberately minimal payload; no paths or trading facts fit."""
    if not _IDENTIFIER.fullmatch(emitter_id):
        raise ValueError("invalid emitter_id")
    if not _IDENTIFIER.fullmatch(collector_group):
        raise ValueError("invalid collector_group")
    if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
        raise ValueError("sequence must be a non-negative integer")
    if source_status not in SOURCE_STATUSES:
        raise ValueError("unsupported source_status")
    if not _SHA256.fullmatch(evidence_sha256):
        raise ValueError("evidence_sha256 must be lowercase SHA-256 hex")
    emitted = _utc(emitted_at)
    observed = _utc(source_observed_at)
    if observed > emitted:
        raise ValueError("source_observed_at cannot follow emitted_at")
    return {
        "schema_version": 1,
        "contract_version": CONTRACT_VERSION,
        "emitter_id": emitter_id,
        "collector_group": collector_group,
        "sequence": int(sequence),
        "emitted_at": _timestamp(emitted),
        "source_observed_at": _timestamp(observed),
        "source_status": source_status,
        "evidence_sha256": evidence_sha256,
        "real_order_submission": False,
    }


def canonical_payload_bytes(payload: Mapping[str, Any]) -> bytes:
    if frozenset(payload) != PAYLOAD_FIELDS:
        raise ValueError("payload fields do not match the frozen contract")
    # Rebuild to enforce types, timestamp ordering, authority, and identifiers.
    if payload.get("schema_version") != 1:
        raise ValueError("unsupported schema_version")
    if payload.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported contract_version")
    if payload.get("real_order_submission") is not False:
        raise ValueError("dead-man payload cannot carry order authority")
    rebuilt = build_payload(
        emitter_id=str(payload["emitter_id"]),
        collector_group=str(payload["collector_group"]),
        sequence=payload["sequence"],
        emitted_at=_utc(payload["emitted_at"]),
        source_observed_at=_utc(payload["source_observed_at"]),
        source_status=str(payload["source_status"]),
        evidence_sha256=str(payload["evidence_sha256"]),
    )
    return json.dumps(
        rebuilt, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")


def sign_payload(
    payload: Mapping[str, Any], *, key_id: str, secret: bytes
) -> dict[str, Any]:
    if not _IDENTIFIER.fullmatch(key_id):
        raise ValueError("invalid key_id")
    if len(secret) < 32:
        raise ValueError("dead-man signing secret must be at least 32 bytes")
    signature = hmac.new(
        secret, canonical_payload_bytes(payload), hashlib.sha256
    ).hexdigest()
    return {
        "payload": dict(payload),
        "key_id": key_id,
        "algorithm": ALGORITHM,
        "signature": signature,
    }


def verify_envelope(
    envelope: Mapping[str, Any],
    *,
    secret: bytes,
    expected_key_id: str,
    expected_emitter_id: str,
    expected_collector_group: str,
    received_at: datetime,
    policy: DeadManPolicy,
) -> dict[str, Any]:
    if frozenset(envelope) != ENVELOPE_FIELDS:
        raise ValueError("envelope fields do not match the frozen contract")
    if envelope.get("algorithm") != ALGORITHM:
        raise ValueError("unsupported signature algorithm")
    if envelope.get("key_id") != expected_key_id:
        raise ValueError("unexpected key_id")
    payload = envelope.get("payload")
    if not isinstance(payload, Mapping):
        raise ValueError("payload must be an object")
    canonical = canonical_payload_bytes(payload)
    if len(secret) < 32:
        raise ValueError("dead-man verification secret must be at least 32 bytes")
    expected = hmac.new(secret, canonical, hashlib.sha256).hexdigest()
    supplied = str(envelope.get("signature", ""))
    if not hmac.compare_digest(expected, supplied):
        raise ValueError("invalid signature")
    if payload["emitter_id"] != expected_emitter_id:
        raise ValueError("unexpected emitter_id")
    if payload["collector_group"] != expected_collector_group:
        raise ValueError("unexpected collector_group")
    received = _utc(received_at)
    emitted = _utc(payload["emitted_at"])
    age = (received - emitted).total_seconds()
    if age > policy.maximum_payload_age_seconds:
        raise ValueError("payload is stale")
    if age < -policy.maximum_future_skew_seconds:
        raise ValueError("payload timestamp is too far in the future")
    return dict(payload)


def ingest_delivery(
    state: ReceiverState,
    envelope: Mapping[str, Any],
    *,
    secret: bytes,
    expected_key_id: str,
    expected_collector_group: str,
    received_at: datetime,
    policy: DeadManPolicy,
) -> ReceiverState:
    payload = verify_envelope(
        envelope,
        secret=secret,
        expected_key_id=expected_key_id,
        expected_emitter_id=state.emitter_id,
        expected_collector_group=expected_collector_group,
        received_at=received_at,
        policy=policy,
    )
    sequence = int(payload["sequence"])
    if state.last_sequence is not None and sequence <= state.last_sequence:
        raise ValueError("replayed or out-of-order sequence")
    source_status = str(payload["source_status"])
    incident_open = state.open_incident_id is not None
    recovery_count = (
        state.recovery_delivery_count + 1
        if incident_open and source_status == "HEALTHY"
        else 0
    )
    if incident_open:
        status = (
            "RECOVERY_PENDING_ACK"
            if recovery_count >= policy.recovery_consecutive_deliveries
            else "INCIDENT_OPEN"
        )
    else:
        status = "HEALTHY" if source_status == "HEALTHY" else "SOURCE_DEGRADED"
    return replace(
        state,
        status=status,
        last_sequence=sequence,
        last_received_at=_utc(received_at),
        recovery_delivery_count=recovery_count,
        last_source_status=source_status,
    )


def evaluate_silence(
    state: ReceiverState, *, now: datetime, policy: DeadManPolicy
) -> ReceiverState:
    if state.last_received_at is None:
        return state
    if (_utc(now) - _utc(state.last_received_at)).total_seconds() <= policy.maximum_silence_seconds:
        return state
    incident_id = state.open_incident_id or hashlib.sha256(
        (
            f"{state.emitter_id}|{state.last_sequence}|"
            f"{_timestamp(state.last_received_at)}"
        ).encode("ascii")
    ).hexdigest()[:24]
    return replace(
        state,
        status="INCIDENT_OPEN",
        open_incident_id=incident_id,
        recovery_delivery_count=0,
    )


def acknowledge_recovery(
    state: ReceiverState, *, incident_id: str
) -> ReceiverState:
    if state.status != "RECOVERY_PENDING_ACK":
        raise ValueError("recovery is not ready for acknowledgment")
    if not hmac.compare_digest(state.open_incident_id or "", incident_id):
        raise ValueError("incident_id does not match the open incident")
    return replace(
        state,
        status=(
            "HEALTHY" if state.last_source_status == "HEALTHY" else "SOURCE_DEGRADED"
        ),
        open_incident_id=None,
        recovery_delivery_count=0,
    )
