"""Pure closed-bar observer for prospective HTF shadow trades."""

from __future__ import annotations

from core.domain import (
    Candlestick,
    HTFShadowTradeObservation,
    HTFShadowTradePlan,
    ShadowTradeOutcome,
    SignalSide,
)


class ProspectiveShadowTradeObserver:
    def observe(
        self,
        plan: HTFShadowTradePlan,
        candle: Candlestick,
        *,
        prior_mfe_r: float = 0.0,
        prior_mae_r: float = 0.0,
    ) -> HTFShadowTradeObservation:
        if candle.symbol != plan.symbol or candle.timeframe != "1h":
            raise ValueError("shadow observation requires the plan's 1H candle")
        if candle.available_at <= plan.opened_at:
            raise ValueError("shadow observation candle must close after entry")
        risk = abs(plan.entry_price - plan.stop_loss)
        favorable = (
            (candle.high - plan.entry_price) / risk
            if plan.side is SignalSide.BUY
            else (plan.entry_price - candle.low) / risk
        )
        adverse = (
            (plan.entry_price - candle.low) / risk
            if plan.side is SignalSide.BUY
            else (candle.high - plan.entry_price) / risk
        )
        mfe_r = max(prior_mfe_r, favorable, 0.0)
        mae_r = max(prior_mae_r, adverse, 0.0)
        stop = candle.low <= plan.stop_loss if plan.side is SignalSide.BUY else candle.high >= plan.stop_loss
        target = candle.high >= plan.take_profit if plan.side is SignalSide.BUY else candle.low <= plan.take_profit
        if stop and target:
            outcome = ShadowTradeOutcome.SAME_BAR_STOP_TARGET_AMBIGUITY
            gross_r = -1.0
            exit_price = plan.stop_loss
        elif stop:
            outcome = ShadowTradeOutcome.STOP_LOSS
            gross_r = -1.0
            exit_price = plan.stop_loss
        elif target:
            outcome = ShadowTradeOutcome.TAKE_PROFIT
            gross_r = plan.structural_rr
            exit_price = plan.take_profit
        else:
            return HTFShadowTradeObservation(
                plan.trade_id,
                candle.available_at,
                ShadowTradeOutcome.OPEN,
                mfe_r,
                mae_r,
                None,
                None,
                None,
            )
        fees_r = plan.commission_rate * (plan.entry_price + exit_price) / risk
        return HTFShadowTradeObservation(
            plan.trade_id,
            candle.available_at,
            outcome,
            mfe_r,
            mae_r,
            gross_r,
            fees_r,
            gross_r - fees_r,
        )
