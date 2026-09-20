"""Immutable large-order scheduling suitability decisions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite

from .signal import SignalSide


class SchedulingVerdict(str, Enum):
    DIRECT_MARKET = "DIRECT_MARKET"
    TWAP_CANDIDATE = "TWAP_CANDIDATE"
    VETO_INSUFFICIENT_DEPTH = "VETO_INSUFFICIENT_DEPTH"


class SchedulingReason(str, Enum):
    DIRECT_COST_WITHIN_LIMITS = "DIRECT_COST_WITHIN_LIMITS"
    TOP_LEVEL_MATERIALITY = "TOP_LEVEL_MATERIALITY"
    MULTI_LEVEL_BOOK_WALK = "MULTI_LEVEL_BOOK_WALK"
    DIRECT_SLIPPAGE_LIMIT = "DIRECT_SLIPPAGE_LIMIT"
    PARTIAL_VISIBLE_FILL = "PARTIAL_VISIBLE_FILL"


@dataclass(frozen=True, slots=True)
class ExecutionSchedulingDecision:
    trade_id: str
    confirmation_signal_id: str
    symbol: str
    side: SignalSide
    reference_notional: float
    decision_at: datetime
    verdict: SchedulingVerdict
    reason_code: SchedulingReason
    visible_fill_fraction: float
    size_to_top_ratio: float
    consumed_levels: int
    estimated_slippage_bps: float
    max_direct_top_ratio: float
    max_direct_levels: int
    max_direct_slippage_bps: float
    policy_version: str

    def __post_init__(self) -> None:
        if not all((self.trade_id, self.confirmation_signal_id, self.symbol, self.policy_version)):
            raise ValueError("scheduling decision identity must not be empty")
        if self.decision_at.tzinfo is None or self.decision_at.utcoffset() != timedelta(0):
            raise ValueError("scheduling decision_at must use UTC")
        values = (
            self.reference_notional, self.visible_fill_fraction,
            self.size_to_top_ratio, self.estimated_slippage_bps,
            self.max_direct_top_ratio, self.max_direct_slippage_bps,
        )
        if any(not isfinite(value) for value in values):
            raise ValueError("scheduling values must be finite")
        if self.reference_notional <= 0 or not 0 < self.visible_fill_fraction <= 1:
            raise ValueError("scheduling size/fill values are invalid")
        if min(
            self.size_to_top_ratio, self.estimated_slippage_bps,
            self.max_direct_top_ratio, self.max_direct_slippage_bps,
        ) < 0:
            raise ValueError("scheduling impact values must be non-negative")
        if self.consumed_levels <= 0 or self.max_direct_levels <= 0:
            raise ValueError("scheduling level counts must be positive")
