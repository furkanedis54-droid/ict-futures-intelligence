"""Immutable paper-order lifecycle facts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isclose, isfinite

from .signal import SignalSide


class PaperOrderStatus(str, Enum):
    NEW = "NEW"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class PaperOrderReason(str, Enum):
    ORDER_ACCEPTED = "ORDER_ACCEPTED"
    FULL_VISIBLE_FILL = "FULL_VISIBLE_FILL"
    PARTIAL_VISIBLE_FILL = "PARTIAL_VISIBLE_FILL"
    REMAINDER_CANCELED_IOC = "REMAINDER_CANCELED_IOC"
    DEPTH_UNAVAILABLE = "DEPTH_UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class PaperOrderEvent:
    order_id: str
    sequence: int
    trade_id: str
    confirmation_signal_id: str
    symbol: str
    side: SignalSide
    requested_quote_notional: float
    requested_base_quantity: float
    cumulative_filled_base_quantity: float
    average_fill_price: float | None
    status: PaperOrderStatus
    reason_code: PaperOrderReason
    event_at: datetime
    depth_update_id: int | None
    policy_version: str

    def __post_init__(self) -> None:
        if not all((self.order_id, self.trade_id, self.confirmation_signal_id, self.symbol, self.policy_version)):
            raise ValueError("paper order identity must not be empty")
        if self.sequence < 0:
            raise ValueError("paper order sequence must be non-negative")
        if self.event_at.tzinfo is None or self.event_at.utcoffset() != timedelta(0):
            raise ValueError("event_at must use UTC")
        values = (
            self.requested_quote_notional, self.requested_base_quantity,
            self.cumulative_filled_base_quantity,
        )
        if any(not isfinite(value) for value in values):
            raise ValueError("paper order quantities must be finite")
        if self.requested_quote_notional <= 0 or self.requested_base_quantity <= 0:
            raise ValueError("paper order requested size must be positive")
        if not 0 <= self.cumulative_filled_base_quantity <= self.requested_base_quantity:
            raise ValueError("paper order cumulative fill is invalid")
        has_fill = self.cumulative_filled_base_quantity > 0
        if has_fill != (self.average_fill_price is not None):
            raise ValueError("average fill price must match cumulative fill")
        if self.average_fill_price is not None and (
            not isfinite(self.average_fill_price) or self.average_fill_price <= 0
        ):
            raise ValueError("average fill price must be finite and positive")
        if self.status is PaperOrderStatus.NEW and (
            self.sequence != 0 or has_fill or self.reason_code is not PaperOrderReason.ORDER_ACCEPTED
        ):
            raise ValueError("NEW must be the empty accepted sequence-zero event")
        if self.status is PaperOrderStatus.PARTIALLY_FILLED and (
            not has_fill
            or isclose(self.cumulative_filled_base_quantity, self.requested_base_quantity)
            or self.reason_code is not PaperOrderReason.PARTIAL_VISIBLE_FILL
        ):
            raise ValueError("PARTIALLY_FILLED must contain an incomplete fill")
        if self.status is PaperOrderStatus.FILLED and (
            not isclose(
                self.cumulative_filled_base_quantity,
                self.requested_base_quantity,
                rel_tol=1e-12,
                abs_tol=1e-12,
            )
            or self.reason_code is not PaperOrderReason.FULL_VISIBLE_FILL
        ):
            raise ValueError("FILLED must contain the complete requested quantity")
        if self.status is PaperOrderStatus.REJECTED and (
            has_fill or self.reason_code is not PaperOrderReason.DEPTH_UNAVAILABLE
        ):
            raise ValueError("REJECTED cannot contain a fill")
