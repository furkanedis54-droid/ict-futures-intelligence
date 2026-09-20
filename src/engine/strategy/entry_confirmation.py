"""Closed-bar retrace and rejection confirmation for a frozen HTF plan."""

from __future__ import annotations

from datetime import datetime, timedelta

from core.domain import (
    Candlestick,
    EntryConfirmationResult,
    EntryConfirmationStatus,
    EntryPolicy,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)


class RetraceRejectionConfirmer:
    POLICY_VERSION = "h1-retrace-rejection-v1"

    def __init__(
        self,
        *,
        validity_window: timedelta = timedelta(hours=24),
        min_rr: float = 1.5,
        policy_version: str = POLICY_VERSION,
    ) -> None:
        if validity_window <= timedelta(0):
            raise ValueError("validity_window must be positive")
        if min_rr < 1.5:
            raise ValueError("min_rr must be at least 1.5")
        if not policy_version:
            raise ValueError("policy_version must not be empty")
        self.validity_window = validity_window
        self.min_rr = float(min_rr)
        self.policy_version = policy_version

    def confirm(
        self,
        signal: TradeSignal,
        candles: list[Candlestick],
        *,
        evaluated_at: datetime | None = None,
    ) -> EntryConfirmationResult:
        expiry_at = signal.created_at + self.validity_window
        cutoff = evaluated_at or expiry_at
        if cutoff.tzinfo is None or cutoff.utcoffset() != timedelta(0):
            raise ValueError("evaluated_at must use UTC")
        if cutoff < signal.created_at:
            raise ValueError("evaluated_at cannot precede signal creation")
        observation_end = min(cutoff, expiry_at)
        eligible = sorted(
            (
                candle for candle in candles
                if candle.symbol == signal.symbol
                and candle.timeframe == signal.timeframe
                and candle.available_at > signal.created_at
                and candle.available_at <= observation_end
            ),
            key=lambda item: (item.available_at, item.event_time),
        )
        touched_at = None
        for candle in eligible:
            if self._stop_touched(signal, candle):
                return self._result(
                    signal,
                    EntryConfirmationStatus.STRUCTURALLY_INVALIDATED,
                    candle.available_at,
                    touched_at,
                )
            if not self._entry_touched(signal, candle):
                continue
            touched_at = touched_at or candle.available_at
            if not self._is_rejection(signal, candle):
                continue
            entry = candle.close
            valid_geometry = (
                signal.stop_loss < entry < signal.take_profit
                if signal.side is SignalSide.BUY
                else signal.take_profit < entry < signal.stop_loss
            )
            if not valid_geometry:
                return self._result(
                    signal,
                    EntryConfirmationStatus.CONFIRMATION_GEOMETRY_INVALID,
                    candle.available_at,
                    touched_at,
                )
            rr = abs(signal.take_profit - entry) / abs(entry - signal.stop_loss)
            if rr < self.min_rr:
                return self._result(
                    signal,
                    EntryConfirmationStatus.CONFIRMATION_RR_BELOW_MINIMUM,
                    candle.available_at,
                    touched_at,
                )
            confirmed = TradeSignal(
                symbol=signal.symbol,
                timeframe=signal.timeframe,
                side=signal.side,
                entry_price=entry,
                stop_loss=signal.stop_loss,
                take_profit=signal.take_profit,
                risk_reward_ratio=rr,
                trigger_candle=candle,
                created_at=candle.available_at,
                setup_type=f"{signal.setup_type}_RETRACE_REJECTION",
                entry_policy=EntryPolicy.MARKET_CONFIRMATION,
                htf_trend_aligned=signal.htf_trend_aligned,
                htf_key_zone_aligned=signal.htf_key_zone_aligned,
            )
            return EntryConfirmationResult(
                base_signal_id=trade_signal_id(signal),
                status=EntryConfirmationStatus.CONFIRMED,
                decision_time=candle.available_at,
                entry_touched_at=touched_at,
                confirmed_signal=confirmed,
                policy_version=self.policy_version,
            )
        if cutoff < expiry_at:
            status = (
                EntryConfirmationStatus.PENDING_AFTER_TOUCH
                if touched_at is not None
                else EntryConfirmationStatus.PENDING_UNTOUCHED
            )
            return self._result(signal, status, cutoff, touched_at)
        status = (
            EntryConfirmationStatus.TOUCHED_WITHOUT_REJECTION
            if touched_at is not None
            else EntryConfirmationStatus.EXPIRED_UNTOUCHED
        )
        return self._result(signal, status, expiry_at, touched_at)

    def _result(self, signal, status, decision_time, touched_at):
        return EntryConfirmationResult(
            base_signal_id=trade_signal_id(signal),
            status=status,
            decision_time=decision_time,
            entry_touched_at=touched_at,
            confirmed_signal=None,
            policy_version=self.policy_version,
        )

    @staticmethod
    def _entry_touched(signal, candle):
        return candle.low <= signal.entry_price <= candle.high

    @staticmethod
    def _stop_touched(signal, candle):
        return (
            candle.low <= signal.stop_loss
            if signal.side is SignalSide.BUY
            else candle.high >= signal.stop_loss
        )

    @staticmethod
    def _is_rejection(signal, candle):
        return (
            candle.close > signal.entry_price and candle.close > candle.open
            if signal.side is SignalSide.BUY
            else candle.close < signal.entry_price and candle.close < candle.open
        )
