"""Pure point-in-time delivery eligibility for manual trade notifications."""

from __future__ import annotations

from datetime import datetime, timedelta
from math import isfinite

from core.domain import (
    Candlestick,
    OpportunityAssessment,
    OpportunityReason,
    OpportunityStage,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)


class OpportunityDeliveryPolicy:
    """Classify whether a frozen limit-entry plan remains manually actionable."""

    def __init__(
        self,
        *,
        max_entry_distance_r: float,
        validity_window: timedelta,
        policy_version: str,
    ) -> None:
        if not isfinite(max_entry_distance_r) or max_entry_distance_r <= 0:
            raise ValueError("max_entry_distance_r must be finite and positive")
        if not isinstance(validity_window, timedelta) or validity_window <= timedelta(0):
            raise ValueError("validity_window must be positive")
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.max_entry_distance_r = float(max_entry_distance_r)
        self.validity_window = validity_window
        self.policy_version = policy_version

    def assess(
        self,
        signal: TradeSignal,
        candles: list[Candlestick],
        *,
        current_price: float,
        evaluated_at: datetime,
    ) -> OpportunityAssessment:
        self._require_utc(evaluated_at)
        if evaluated_at < signal.created_at:
            raise ValueError("evaluated_at cannot precede signal creation")
        if not isfinite(current_price) or current_price <= 0:
            raise ValueError("current_price must be finite and positive")
        eligible = sorted(
            (
                candle for candle in candles
                if candle.symbol == signal.symbol
                and candle.available_at > signal.created_at
                and candle.available_at <= evaluated_at
            ),
            key=lambda item: (item.available_at, item.event_time),
        )
        valid_until = signal.created_at + self.validity_window
        invalidated_at = next(
            (
                candle.available_at for candle in eligible
                if self._stop_touched(signal, candle)
            ),
            None,
        )
        touched_at = next(
            (
                candle.available_at for candle in eligible
                if self._entry_touched(signal, candle)
            ),
            None,
        )
        distance_r = self._entry_distance_r(signal, current_price)

        if invalidated_at is not None:
            stage = OpportunityStage.INVALIDATED
            reason = OpportunityReason.STRUCTURAL_INVALIDATION_TOUCHED
        elif touched_at is not None or self._quote_passed_entry(signal, current_price):
            stage = OpportunityStage.MISSED
            reason = OpportunityReason.ENTRY_TOUCHED_BEFORE_ASSESSMENT
            touched_at = touched_at or evaluated_at
        elif evaluated_at > valid_until:
            stage = OpportunityStage.EXPIRED
            reason = OpportunityReason.VALIDITY_WINDOW_EXPIRED
        elif distance_r <= self.max_entry_distance_r:
            stage = OpportunityStage.ACTIONABLE
            reason = OpportunityReason.ENTRY_ACTIONABLE
        else:
            stage = OpportunityStage.ARMED
            reason = OpportunityReason.WAITING_FOR_RETRACE

        return OpportunityAssessment(
            signal_id=trade_signal_id(signal),
            stage=stage,
            reason_code=reason,
            evaluated_at=evaluated_at,
            current_price=current_price,
            entry_distance_r=distance_r,
            valid_until=valid_until,
            entry_touched_at=touched_at,
            policy_version=self.policy_version,
        )

    @staticmethod
    def _entry_touched(signal, candle):
        return candle.low <= signal.entry_price <= candle.high

    @staticmethod
    def _stop_touched(signal, candle):
        return candle.low <= signal.stop_loss if signal.side is SignalSide.BUY else candle.high >= signal.stop_loss

    @staticmethod
    def _quote_passed_entry(signal, price):
        return price < signal.entry_price if signal.side is SignalSide.BUY else price > signal.entry_price

    @staticmethod
    def _entry_distance_r(signal, price):
        risk = abs(signal.entry_price - signal.stop_loss)
        return (price - signal.entry_price) / risk if signal.side is SignalSide.BUY else (signal.entry_price - price) / risk

    @staticmethod
    def _require_utc(value):
        if not isinstance(value, datetime):
            raise TypeError("evaluated_at must be a datetime")
        if value.tzinfo is None or value.utcoffset() != timedelta(0):
            raise ValueError("evaluated_at must use UTC")
