"""Pure cost-sensitivity projection for closed prospective trades."""

from __future__ import annotations

from datetime import timedelta

from core.domain import (
    CostStressContext,
    CostStressResult,
    CostStressStatus,
    HTFShadowTradeObservation,
    HTFShadowTradePlan,
    ShadowTradeOutcome,
)


class ExecutionCostStressEngine:
    def __init__(
        self,
        policy_version: str = "exp0022-cost-stress-v1",
        funding_interval: timedelta = timedelta(hours=8),
    ) -> None:
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.policy_version = policy_version
        if funding_interval <= timedelta(0):
            raise ValueError("funding_interval must be positive")
        self.funding_interval = funding_interval

    def project(
        self,
        plan: HTFShadowTradePlan,
        observation: HTFShadowTradeObservation,
        context: CostStressContext,
        multiplier: int,
    ) -> CostStressResult:
        if observation.trade_id != plan.trade_id:
            raise ValueError("observation does not belong to plan")
        if observation.outcome is ShadowTradeOutcome.OPEN:
            raise ValueError("cost stress requires a closed observation")
        if multiplier not in {1, 2, 3}:
            raise ValueError("multiplier must be 1, 2, or 3")
        assert observation.gross_r is not None
        assert observation.fees_r is not None
        risk = abs(plan.entry_price - plan.stop_loss)
        funding_events = self._funding_events(
            plan.opened_at, observation.observed_at, context.next_funding_at
        )
        commission_r = observation.fees_r * multiplier
        spread_r = (
            plan.entry_price * context.spread_bps / 10_000.0 / risk * multiplier
        )
        funding_r = (
            plan.entry_price * abs(context.funding_rate) * funding_events
            / risk * multiplier
        )
        if context.visible_fill_fraction < 1.0:
            return CostStressResult(
                plan.trade_id, observation.observed_at,
                context.reference_notional, multiplier,
                CostStressStatus.PARTIAL_VISIBLE_FILL,
                context.visible_fill_fraction, funding_events,
                observation.gross_r, commission_r, spread_r, None,
                funding_r, None, self.policy_version,
            )
        slippage_r = (
            plan.entry_price
            * (context.entry_slippage_bps + context.exit_slippage_bps)
            / 10_000.0 / risk * multiplier
        )
        net_r = observation.gross_r - commission_r - spread_r - slippage_r - funding_r
        return CostStressResult(
            plan.trade_id, observation.observed_at,
            context.reference_notional, multiplier, CostStressStatus.COMPLETE,
            context.visible_fill_fraction, funding_events,
            observation.gross_r, commission_r, spread_r, slippage_r,
            funding_r, net_r, self.policy_version,
        )

    def _funding_events(self, opened_at, closed_at, next_funding_at) -> int:
        if next_funding_at < opened_at:
            periods = int((opened_at - next_funding_at) // self.funding_interval) + 1
            next_funding_at += self.funding_interval * periods
        if closed_at < next_funding_at:
            return 0
        return int((closed_at - next_funding_at) // self.funding_interval) + 1
