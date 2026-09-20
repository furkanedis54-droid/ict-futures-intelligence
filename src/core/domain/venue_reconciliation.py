"""Immutable contracts for demo/live venue order-state reconciliation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isclose, isfinite


class VenueOrderStatus(str, Enum):
    SUBMITTED = "SUBMITTED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"
    UNKNOWN = "UNKNOWN"


class VenueUpdateSource(str, Enum):
    STREAM = "STREAM"
    SNAPSHOT = "SNAPSHOT"


class ReconciliationDisposition(str, Enum):
    APPLIED = "APPLIED"
    SUPPRESSED = "SUPPRESSED"
    QUERY_REQUIRED = "QUERY_REQUIRED"
    CONFLICT = "CONFLICT"


class ReconciliationReason(str, Enum):
    VENUE_UPDATE_APPLIED = "VENUE_UPDATE_APPLIED"
    SNAPSHOT_GAP_RECOVERED = "SNAPSHOT_GAP_RECOVERED"
    DUPLICATE_EVENT = "DUPLICATE_EVENT"
    STALE_SEQUENCE = "STALE_SEQUENCE"
    SEQUENCE_GAP = "SEQUENCE_GAP"
    SEQUENCE_CONFLICT = "SEQUENCE_CONFLICT"
    IDENTITY_MISMATCH = "IDENTITY_MISMATCH"
    INVALID_TRANSITION = "INVALID_TRANSITION"
    FILL_REGRESSION = "FILL_REGRESSION"
    ACK_TIMEOUT_QUERY_ONLY = "ACK_TIMEOUT_QUERY_ONLY"


def _require_utc(value: datetime, name: str) -> None:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError(f"{name} must use UTC")


@dataclass(frozen=True, slots=True)
class VenueOrderUpdate:
    event_id: str
    client_order_id: str
    venue_order_id: str | None
    venue_sequence: int
    status: VenueOrderStatus
    requested_quantity: float
    cumulative_filled_quantity: float
    average_fill_price: float | None
    venue_event_at: datetime
    received_at: datetime
    source: VenueUpdateSource = VenueUpdateSource.STREAM

    def __post_init__(self) -> None:
        if not self.event_id or not self.client_order_id:
            raise ValueError("venue update identity must not be empty")
        if self.venue_sequence <= 0:
            raise ValueError("venue_sequence must be positive")
        if not isinstance(self.status, VenueOrderStatus):
            raise TypeError("status must be a VenueOrderStatus")
        if not isinstance(self.source, VenueUpdateSource):
            raise TypeError("source must be a VenueUpdateSource")
        if self.status in {VenueOrderStatus.SUBMITTED, VenueOrderStatus.UNKNOWN}:
            raise ValueError("venue updates cannot publish local-only statuses")
        _require_utc(self.venue_event_at, "venue_event_at")
        _require_utc(self.received_at, "received_at")
        if self.received_at < self.venue_event_at:
            raise ValueError("received_at cannot predate venue_event_at")
        quantities = self.requested_quantity, self.cumulative_filled_quantity
        if any(not isfinite(value) for value in quantities):
            raise ValueError("venue quantities must be finite")
        if self.requested_quantity <= 0:
            raise ValueError("requested_quantity must be positive")
        if not 0 <= self.cumulative_filled_quantity <= self.requested_quantity:
            raise ValueError("cumulative fill must be within requested quantity")
        has_fill = self.cumulative_filled_quantity > 0
        if has_fill != (self.average_fill_price is not None):
            raise ValueError("average fill must match cumulative fill")
        if self.average_fill_price is not None and (
            not isfinite(self.average_fill_price) or self.average_fill_price <= 0
        ):
            raise ValueError("average fill price must be finite and positive")
        if self.status is VenueOrderStatus.FILLED and not isclose(
            self.cumulative_filled_quantity,
            self.requested_quantity,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ):
            raise ValueError("FILLED requires the complete requested quantity")
        if self.status in {VenueOrderStatus.ACKNOWLEDGED, VenueOrderStatus.REJECTED} and has_fill:
            raise ValueError(f"{self.status.value} cannot contain a fill")


@dataclass(frozen=True, slots=True)
class VenueOrderState:
    client_order_id: str
    venue_order_id: str | None
    requested_quantity: float
    status: VenueOrderStatus
    cumulative_filled_quantity: float
    average_fill_price: float | None
    last_venue_sequence: int
    seen_event_ids: tuple[str, ...]
    submitted_at: datetime
    updated_at: datetime
    policy_version: str = "venue-order-reconciliation-v1"

    def __post_init__(self) -> None:
        if not self.client_order_id or not self.policy_version:
            raise ValueError("venue state identity must not be empty")
        _require_utc(self.submitted_at, "submitted_at")
        _require_utc(self.updated_at, "updated_at")
        if self.updated_at < self.submitted_at:
            raise ValueError("updated_at cannot predate submission")
        if self.requested_quantity <= 0 or not isfinite(self.requested_quantity):
            raise ValueError("requested_quantity must be finite and positive")
        if not 0 <= self.cumulative_filled_quantity <= self.requested_quantity:
            raise ValueError("state cumulative fill is invalid")
        has_fill = self.cumulative_filled_quantity > 0
        if has_fill != (self.average_fill_price is not None):
            raise ValueError("state average fill must match cumulative fill")
        if self.average_fill_price is not None and (
            not isfinite(self.average_fill_price) or self.average_fill_price <= 0
        ):
            raise ValueError("state average fill must be finite and positive")
        if self.status is VenueOrderStatus.FILLED and not isclose(
            self.cumulative_filled_quantity,
            self.requested_quantity,
            rel_tol=1e-12,
            abs_tol=1e-12,
        ):
            raise ValueError("FILLED state requires the complete quantity")
        if self.last_venue_sequence < 0:
            raise ValueError("last_venue_sequence must be non-negative")
        if len(set(self.seen_event_ids)) != len(self.seen_event_ids):
            raise ValueError("seen event ids must be unique")


@dataclass(frozen=True, slots=True)
class VenueReconciliationDecision:
    disposition: ReconciliationDisposition
    reason_code: ReconciliationReason
    state: VenueOrderState
    resubmit_allowed: bool = False

    def __post_init__(self) -> None:
        if self.resubmit_allowed:
            raise ValueError("reconciliation never authorizes blind resubmission")
