"""Deterministic IOC paper execution against a bounded visible book."""

from __future__ import annotations

from datetime import datetime

from core.domain import (
    DepthExecutionSnapshot,
    HTFShadowTradePlan,
    PaperOrderEvent,
    PaperOrderReason,
    PaperOrderStatus,
)


class PaperMarketOrderSimulator:
    _ALLOWED = {
        PaperOrderStatus.NEW: {
            PaperOrderStatus.PARTIALLY_FILLED,
            PaperOrderStatus.FILLED,
            PaperOrderStatus.CANCELED,
            PaperOrderStatus.REJECTED,
            PaperOrderStatus.EXPIRED,
        },
        PaperOrderStatus.PARTIALLY_FILLED: {
            PaperOrderStatus.FILLED,
            PaperOrderStatus.CANCELED,
        },
        PaperOrderStatus.FILLED: set(),
        PaperOrderStatus.CANCELED: set(),
        PaperOrderStatus.REJECTED: set(),
        PaperOrderStatus.EXPIRED: set(),
    }

    def __init__(self, policy_version: str = "exp0022-paper-market-ioc-v1") -> None:
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.policy_version = policy_version

    def simulate(
        self,
        plan: HTFShadowTradePlan,
        quote_notional: float,
        *,
        created_at: datetime,
        terminal_at: datetime,
        depth: DepthExecutionSnapshot | None,
    ) -> tuple[PaperOrderEvent, ...]:
        order_id = f"{plan.trade_id}:paper-market:{quote_notional!r}"
        requested_base = quote_notional / plan.entry_price
        new = self._event(
            order_id, 0, plan, quote_notional, requested_base, 0.0, None,
            PaperOrderStatus.NEW, PaperOrderReason.ORDER_ACCEPTED, created_at, None,
        )
        if terminal_at < created_at:
            raise ValueError("paper terminal time cannot precede creation")
        if depth is None:
            rejected = self._event(
                order_id, 1, plan, quote_notional, requested_base, 0.0, None,
                PaperOrderStatus.REJECTED, PaperOrderReason.DEPTH_UNAVAILABLE,
                terminal_at, None,
            )
            events = new, rejected
            self.validate_history(events)
            return events
        if depth.captured_at < created_at:
            raise ValueError("paper fill depth cannot predate order creation")
        estimate = depth.estimate_base_quantity(
            plan.side,
            requested_base,
            reference_quote_notional=quote_notional,
        )
        filled = estimate.filled_base_quantity
        fill_fraction = filled / requested_base
        if fill_fraction >= 1.0 - 1e-12:
            filled_event = self._event(
                order_id, 1, plan, quote_notional, requested_base,
                requested_base, estimate.average_price,
                PaperOrderStatus.FILLED, PaperOrderReason.FULL_VISIBLE_FILL,
                depth.captured_at, depth.last_update_id,
            )
            events = new, filled_event
            self.validate_history(events)
            return events
        partial = self._event(
            order_id, 1, plan, quote_notional, requested_base, filled,
            estimate.average_price, PaperOrderStatus.PARTIALLY_FILLED,
            PaperOrderReason.PARTIAL_VISIBLE_FILL, depth.captured_at,
            depth.last_update_id,
        )
        canceled = self._event(
            order_id, 2, plan, quote_notional, requested_base, filled,
            estimate.average_price, PaperOrderStatus.CANCELED,
            PaperOrderReason.REMAINDER_CANCELED_IOC, depth.captured_at,
            depth.last_update_id,
        )
        events = new, partial, canceled
        self.validate_history(events)
        return events

    @classmethod
    def validate_history(cls, events: tuple[PaperOrderEvent, ...]) -> None:
        if not events or events[0].status is not PaperOrderStatus.NEW:
            raise ValueError("paper order history must begin with NEW")
        identity = events[0].order_id
        for expected_sequence, event in enumerate(events):
            if event.order_id != identity or event.sequence != expected_sequence:
                raise ValueError("paper order history identity/sequence is invalid")
            if expected_sequence and event.event_at < events[expected_sequence - 1].event_at:
                raise ValueError("paper order event time cannot move backwards")
            if expected_sequence and event.status not in cls._ALLOWED[events[expected_sequence - 1].status]:
                raise ValueError("invalid paper order status transition")
        if cls._ALLOWED[events[-1].status]:
            raise ValueError("paper order history must end in a terminal status")

    def _event(
        self, order_id, sequence, plan, quote_notional, requested_base,
        filled_base, average_fill, status, reason, event_at, depth_update_id,
    ) -> PaperOrderEvent:
        return PaperOrderEvent(
            order_id=order_id, sequence=sequence, trade_id=plan.trade_id,
            confirmation_signal_id=plan.confirmation_signal_id,
            symbol=plan.symbol, side=plan.side,
            requested_quote_notional=float(quote_notional),
            requested_base_quantity=requested_base,
            cumulative_filled_base_quantity=filled_base,
            average_fill_price=average_fill,
            status=status, reason_code=reason, event_at=event_at,
            depth_update_id=depth_update_id, policy_version=self.policy_version,
        )
