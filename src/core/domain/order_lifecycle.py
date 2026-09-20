"""Immutable pending-order lifecycle research contracts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from .execution import Order, OrderStatus
from .signal import SignalSide, TradeSignal
from .structure import MarketTrend, StructureBreak, StructureBreakType


class OrderLifecycleReason(str, Enum):
    MAX_PENDING_AGE_EXCEEDED = "MAX_PENDING_AGE_EXCEEDED"
    OPPOSING_MSS_CONFIRMED = "OPPOSING_MSS_CONFIRMED"
    NEWER_SAME_SIDE_SIGNAL = "NEWER_SAME_SIDE_SIGNAL"


def _require_utc(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError(f"{field_name} must use UTC")


@dataclass(frozen=True, slots=True)
class PendingOrderExpiry:
    order_id: str
    signal_id: str
    decision_time: datetime
    expires_at: datetime
    evaluated_at: datetime
    reason_code: str
    stage: str
    policy_version: str

    def __post_init__(self) -> None:
        if not self.order_id or not self.signal_id or not self.policy_version:
            raise ValueError("expiry identity fields must not be empty")
        for name, value in (
            ("decision_time", self.decision_time),
            ("expires_at", self.expires_at),
            ("evaluated_at", self.evaluated_at),
        ):
            _require_utc(value, name)
        if self.expires_at <= self.decision_time:
            raise ValueError("expires_at must follow decision_time")
        if self.evaluated_at <= self.expires_at:
            raise ValueError("expiry is effective only after expires_at")
        if self.reason_code != OrderLifecycleReason.MAX_PENDING_AGE_EXCEEDED.value:
            raise ValueError("unsupported pending-order expiry reason")
        if self.stage != "EXECUTION_PENDING_ORDER_LIFECYCLE":
            raise ValueError("invalid pending-order lifecycle stage")


@dataclass(frozen=True, slots=True)
class PendingOrderLifecyclePolicy:
    """Causal bar-count TTL; ``None`` preserves the unlimited baseline."""

    max_pending_bars: int | None
    bar_duration: timedelta
    policy_version: str

    def __post_init__(self) -> None:
        if self.max_pending_bars is not None and (
            not isinstance(self.max_pending_bars, int)
            or isinstance(self.max_pending_bars, bool)
            or self.max_pending_bars <= 0
        ):
            raise ValueError("max_pending_bars must be a positive integer or None")
        if self.bar_duration <= timedelta(0):
            raise ValueError("bar_duration must be positive")
        if not self.policy_version:
            raise ValueError("policy_version must not be empty")

    def evaluate(self, order: Order, as_of: datetime) -> PendingOrderExpiry | None:
        _require_utc(as_of, "as_of")
        if order.status is not OrderStatus.PENDING or self.max_pending_bars is None:
            return None
        expires_at = order.created_at + self.bar_duration * self.max_pending_bars
        if as_of <= expires_at:
            return None
        return PendingOrderExpiry(
            order_id=order.order_id,
            signal_id=order.signal_id,
            decision_time=order.created_at,
            expires_at=expires_at,
            evaluated_at=as_of,
            reason_code=OrderLifecycleReason.MAX_PENDING_AGE_EXCEEDED.value,
            stage="EXECUTION_PENDING_ORDER_LIFECYCLE",
            policy_version=self.policy_version,
        )


@dataclass(frozen=True, slots=True)
class PendingOrderInvalidation:
    order_id: str
    signal_id: str
    decision_time: datetime
    invalidated_at: datetime
    reason_code: str
    stage: str
    policy_version: str
    evidence_ref: str

    def __post_init__(self) -> None:
        if not all(
            (self.order_id, self.signal_id, self.policy_version, self.evidence_ref)
        ):
            raise ValueError("invalidation identity fields must not be empty")
        _require_utc(self.decision_time, "decision_time")
        _require_utc(self.invalidated_at, "invalidated_at")
        if self.invalidated_at <= self.decision_time:
            raise ValueError("invalidation must follow the order decision")
        if self.reason_code not in {
            OrderLifecycleReason.OPPOSING_MSS_CONFIRMED.value,
            OrderLifecycleReason.NEWER_SAME_SIDE_SIGNAL.value,
        }:
            raise ValueError("unsupported structural invalidation reason")
        if self.stage != "EXECUTION_PENDING_ORDER_LIFECYCLE":
            raise ValueError("invalid pending-order lifecycle stage")


@dataclass(frozen=True, slots=True)
class StructuralFreshnessPolicy:
    invalidate_on_opposing_mss: bool
    supersede_on_newer_same_side_signal: bool
    policy_version: str

    def __post_init__(self) -> None:
        if not isinstance(self.invalidate_on_opposing_mss, bool):
            raise TypeError("invalidate_on_opposing_mss must be a bool")
        if not isinstance(self.supersede_on_newer_same_side_signal, bool):
            raise TypeError("supersede_on_newer_same_side_signal must be a bool")
        if not self.policy_version:
            raise ValueError("policy_version must not be empty")

    def opposing_mss(
        self,
        order: Order,
        breaks: list[StructureBreak],
        *,
        as_of: datetime,
    ) -> PendingOrderInvalidation | None:
        _require_utc(as_of, "as_of")
        if not self.invalidate_on_opposing_mss or order.status is not OrderStatus.PENDING:
            return None
        opposing = (
            MarketTrend.BEARISH
            if order.side is SignalSide.BUY
            else MarketTrend.BULLISH
        )
        eligible = [
            item for item in breaks
            if item.symbol == order.symbol
            and item.break_type is StructureBreakType.MSS
            and item.direction is opposing
            and order.created_at < item.confirmed_at < as_of
        ]
        if not eligible:
            return None
        event = min(eligible, key=lambda item: item.confirmed_at)
        return PendingOrderInvalidation(
            order_id=order.order_id,
            signal_id=order.signal_id,
            decision_time=order.created_at,
            invalidated_at=event.confirmed_at,
            reason_code=OrderLifecycleReason.OPPOSING_MSS_CONFIRMED.value,
            stage="EXECUTION_PENDING_ORDER_LIFECYCLE",
            policy_version=self.policy_version,
            evidence_ref=(
                f"mss:{event.symbol}:{event.timeframe}:"
                f"{event.confirmed_at.isoformat()}:{event.direction.value}"
            ),
        )

    def newer_same_side_signal(
        self,
        order: Order,
        signal: TradeSignal,
    ) -> PendingOrderInvalidation | None:
        if (
            not self.supersede_on_newer_same_side_signal
            or order.status is not OrderStatus.PENDING
            or signal.symbol != order.symbol
            or signal.side is not order.side
            or signal.created_at <= order.created_at
        ):
            return None
        return PendingOrderInvalidation(
            order_id=order.order_id,
            signal_id=order.signal_id,
            decision_time=order.created_at,
            invalidated_at=signal.created_at,
            reason_code=OrderLifecycleReason.NEWER_SAME_SIDE_SIGNAL.value,
            stage="EXECUTION_PENDING_ORDER_LIFECYCLE",
            policy_version=self.policy_version,
            evidence_ref=(
                f"signal:{signal.symbol}:{signal.timeframe}:"
                f"{signal.created_at.isoformat()}:{signal.side.value}"
            ),
        )
