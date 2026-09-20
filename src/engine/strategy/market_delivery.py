"""Point-in-time freshness policy for a confirmed market-entry proposal."""

from __future__ import annotations

from datetime import datetime, timedelta
from math import isfinite

from core.domain import (
    EntryPolicy,
    MarketDeliveryAssessment,
    MarketDeliveryReason,
    OpportunityStage,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)


class MarketConfirmationDeliveryPolicy:
    def __init__(
        self,
        *,
        max_adverse_entry_drift_r: float,
        max_confirmation_age: timedelta,
        min_live_rr: float,
        policy_version: str,
    ) -> None:
        if not isfinite(max_adverse_entry_drift_r) or max_adverse_entry_drift_r < 0:
            raise ValueError("max adverse entry drift must be finite and non-negative")
        if max_confirmation_age <= timedelta(0):
            raise ValueError("max confirmation age must be positive")
        if not isfinite(min_live_rr) or min_live_rr < 1.5:
            raise ValueError("min live RR must be at least 1.5")
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.max_drift_r = float(max_adverse_entry_drift_r)
        self.max_age = max_confirmation_age
        self.min_live_rr = float(min_live_rr)
        self.policy_version = policy_version

    def assess(
        self,
        *,
        base_signal_id: str,
        signal: TradeSignal,
        current_price: float,
        evaluated_at: datetime,
        quote_latency_ms: float,
    ) -> MarketDeliveryAssessment:
        if signal.entry_policy is not EntryPolicy.MARKET_CONFIRMATION:
            raise ValueError("market delivery requires MARKET_CONFIRMATION entry policy")
        if evaluated_at.tzinfo is None or evaluated_at.utcoffset() != timedelta(0):
            raise ValueError("evaluated_at must use UTC")
        if evaluated_at < signal.created_at:
            raise ValueError("evaluated_at cannot precede confirmation")
        if not isfinite(current_price) or current_price <= 0:
            raise ValueError("current_price must be finite and positive")
        risk = abs(signal.entry_price - signal.stop_loss)
        adverse_drift_r = (
            (current_price - signal.entry_price) / risk
            if signal.side is SignalSide.BUY
            else (signal.entry_price - current_price) / risk
        )
        reward = (
            signal.take_profit - current_price
            if signal.side is SignalSide.BUY
            else current_price - signal.take_profit
        )
        live_risk = abs(current_price - signal.stop_loss)
        live_rr = reward / live_risk if live_risk else 0.0
        age = evaluated_at - signal.created_at

        if self._stop_passed(signal, current_price):
            stage = OpportunityStage.INVALIDATED
            reason = MarketDeliveryReason.STRUCTURAL_STOP_PASSED
        elif self._target_passed(signal, current_price):
            stage = OpportunityStage.MISSED
            reason = MarketDeliveryReason.TARGET_ALREADY_PASSED
        elif age > self.max_age:
            stage = OpportunityStage.EXPIRED
            reason = MarketDeliveryReason.CONFIRMATION_QUOTE_EXPIRED
        elif live_rr < self.min_live_rr:
            stage = OpportunityStage.MISSED
            reason = MarketDeliveryReason.LIVE_RR_BELOW_MINIMUM
        elif adverse_drift_r > self.max_drift_r:
            stage = OpportunityStage.MISSED
            reason = MarketDeliveryReason.ADVERSE_ENTRY_DRIFT_EXCEEDED
        else:
            stage = OpportunityStage.ACTIONABLE
            reason = MarketDeliveryReason.MARKET_ENTRY_ACTIONABLE

        return MarketDeliveryAssessment(
            base_signal_id=base_signal_id,
            confirmation_signal_id=trade_signal_id(signal),
            stage=stage,
            reason_code=reason,
            confirmation_at=signal.created_at,
            evaluated_at=evaluated_at,
            modeled_entry=signal.entry_price,
            current_price=current_price,
            adverse_entry_drift_r=adverse_drift_r,
            live_rr=live_rr,
            confirmation_age_ms=age.total_seconds() * 1000.0,
            quote_latency_ms=float(quote_latency_ms),
            policy_version=self.policy_version,
        )

    @staticmethod
    def _stop_passed(signal, price):
        return price <= signal.stop_loss if signal.side is SignalSide.BUY else price >= signal.stop_loss

    @staticmethod
    def _target_passed(signal, price):
        return price >= signal.take_profit if signal.side is SignalSide.BUY else price <= signal.take_profit
