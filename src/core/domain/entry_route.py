"""Typed contracts for causal entry-route ablation decisions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .signal import TradeSignal


class EntryRoute(str, Enum):
    H1_REJECTION = "H1_REJECTION"
    CSD = "CSD"
    IFVG = "IFVG"
    CONTROLLED_UNION = "CONTROLLED_UNION"


class EntryRouteStatus(str, Enum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    STRUCTURALLY_INVALIDATED = "STRUCTURALLY_INVALIDATED"
    EXPIRED_UNTOUCHED = "EXPIRED_UNTOUCHED"
    TOUCHED_WITHOUT_CONFIRMATION = "TOUCHED_WITHOUT_CONFIRMATION"
    EXPIRED_WITHOUT_INVERSION = "EXPIRED_WITHOUT_INVERSION"
    INVERTED_WITHOUT_RETEST = "INVERTED_WITHOUT_RETEST"
    NO_ROUTE_CONFIRMED = "NO_ROUTE_CONFIRMED"
    CONFIRMATION_GEOMETRY_INVALID = "CONFIRMATION_GEOMETRY_INVALID"
    CONFIRMATION_RR_BELOW_MINIMUM = "CONFIRMATION_RR_BELOW_MINIMUM"


@dataclass(frozen=True, slots=True)
class EntryRouteResult:
    base_signal_id: str
    route: EntryRoute
    status: EntryRouteStatus
    decision_time: datetime
    confirmed_signal: TradeSignal | None
    satisfied_routes: tuple[EntryRoute, ...]
    policy_version: str

    def __post_init__(self) -> None:
        if not self.base_signal_id or not self.policy_version:
            raise ValueError("route result identity fields must not be empty")
        if (
            self.decision_time.tzinfo is None
            or self.decision_time.utcoffset() != timedelta(0)
        ):
            raise ValueError("decision_time must use UTC")
        confirmed = self.status is EntryRouteStatus.CONFIRMED
        if confirmed != (self.confirmed_signal is not None):
            raise ValueError("only CONFIRMED route results may contain a signal")
        if confirmed and not self.satisfied_routes:
            raise ValueError("confirmed route results require attribution")
        if not confirmed and self.satisfied_routes:
            raise ValueError("non-confirmed route results cannot claim attribution")
        if self.route is not EntryRoute.CONTROLLED_UNION and confirmed:
            if self.satisfied_routes != (self.route,):
                raise ValueError("single-route confirmation attribution must match route")
