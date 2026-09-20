"""Pure direct-market versus TWAP suitability policy."""

from __future__ import annotations

from datetime import datetime

from core.domain import (
    BookWalkEstimate,
    ExecutionSchedulingDecision,
    HTFShadowTradePlan,
    SchedulingReason,
    SchedulingVerdict,
)


class LargeOrderSchedulingPolicy:
    def __init__(
        self,
        *,
        max_direct_top_ratio: float,
        max_direct_levels: int,
        max_direct_slippage_bps: float,
        policy_version: str,
    ) -> None:
        self.max_direct_top_ratio = float(max_direct_top_ratio)
        self.max_direct_levels = int(max_direct_levels)
        self.max_direct_slippage_bps = float(max_direct_slippage_bps)
        self.policy_version = policy_version
        if not policy_version:
            raise ValueError("scheduling policy_version must not be empty")
        if self.max_direct_top_ratio <= 0 or self.max_direct_levels <= 0:
            raise ValueError("direct scheduling thresholds must be positive")
        if self.max_direct_slippage_bps < 0:
            raise ValueError("direct slippage threshold must be non-negative")

    def evaluate(
        self,
        plan: HTFShadowTradePlan,
        estimate: BookWalkEstimate,
        *,
        decision_at: datetime,
    ) -> ExecutionSchedulingDecision:
        if estimate.side is not plan.side:
            raise ValueError("scheduling estimate must match plan side")
        if estimate.fill_fraction < 1.0:
            verdict = SchedulingVerdict.VETO_INSUFFICIENT_DEPTH
            reason = SchedulingReason.PARTIAL_VISIBLE_FILL
        elif estimate.slippage_bps > self.max_direct_slippage_bps:
            verdict = SchedulingVerdict.TWAP_CANDIDATE
            reason = SchedulingReason.DIRECT_SLIPPAGE_LIMIT
        elif estimate.size_to_top_ratio > self.max_direct_top_ratio:
            verdict = SchedulingVerdict.TWAP_CANDIDATE
            reason = SchedulingReason.TOP_LEVEL_MATERIALITY
        elif estimate.consumed_levels > self.max_direct_levels:
            verdict = SchedulingVerdict.TWAP_CANDIDATE
            reason = SchedulingReason.MULTI_LEVEL_BOOK_WALK
        else:
            verdict = SchedulingVerdict.DIRECT_MARKET
            reason = SchedulingReason.DIRECT_COST_WITHIN_LIMITS
        return ExecutionSchedulingDecision(
            trade_id=plan.trade_id,
            confirmation_signal_id=plan.confirmation_signal_id,
            symbol=plan.symbol,
            side=plan.side,
            reference_notional=estimate.requested_quote_notional,
            decision_at=decision_at,
            verdict=verdict,
            reason_code=reason,
            visible_fill_fraction=estimate.fill_fraction,
            size_to_top_ratio=estimate.size_to_top_ratio,
            consumed_levels=estimate.consumed_levels,
            estimated_slippage_bps=estimate.slippage_bps,
            max_direct_top_ratio=self.max_direct_top_ratio,
            max_direct_levels=self.max_direct_levels,
            max_direct_slippage_bps=self.max_direct_slippage_bps,
            policy_version=self.policy_version,
        )
