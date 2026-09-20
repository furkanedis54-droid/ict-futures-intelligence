"""Causal limit-order outcome replay for HTF swing candidates."""

from __future__ import annotations

from datetime import timedelta

from core.domain import (
    Candlestick,
    HTFReplayOutcome,
    HTFTradeReplayResult,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)


class HTFOutcomeReplayer:
    def __init__(
        self,
        *,
        validity_window: timedelta = timedelta(hours=24),
        commission_rate: float = 0.0004,
        breakeven_activation_r: float | None = None,
        entry_mode: str = "LIMIT",
    ) -> None:
        if validity_window <= timedelta(0):
            raise ValueError("validity_window must be positive")
        if not 0 <= commission_rate < 1:
            raise ValueError("commission_rate must be in [0, 1)")
        if breakeven_activation_r is not None and breakeven_activation_r <= 0:
            raise ValueError("breakeven_activation_r must be positive when enabled")
        if entry_mode not in {"LIMIT", "MARKET_AT_SIGNAL"}:
            raise ValueError("entry_mode must be LIMIT or MARKET_AT_SIGNAL")
        self.validity_window = validity_window
        self.commission_rate = float(commission_rate)
        self.breakeven_activation_r = breakeven_activation_r
        self.entry_mode = entry_mode

    def replay(
        self,
        signal: TradeSignal,
        candles: list[Candlestick],
    ) -> HTFTradeReplayResult:
        stream = [
            candle for candle in candles
            if candle.symbol == signal.symbol
            and candle.timeframe == signal.timeframe
            and candle.event_time >= signal.created_at
            and candle.available_at > signal.created_at
        ]
        if not stream:
            raise ValueError("replay requires at least one post-signal candle")
        expiry_at = signal.created_at + self.validity_window
        entry_index = (
            -1
            if self.entry_mode == "MARKET_AT_SIGNAL"
            else next(
                (
                    index for index, candle in enumerate(stream)
                    if candle.available_at <= expiry_at and self._entry_touched(signal, candle)
                ),
                None,
            )
        )
        if entry_index is None:
            fully_observed = stream[-1].available_at >= expiry_at
            closed_at = expiry_at if fully_observed else stream[-1].available_at
            return self._result(
                signal,
                (
                    HTFReplayOutcome.EXPIRED_UNFILLED
                    if fully_observed
                    else HTFReplayOutcome.CENSORED_UNFILLED_END_OF_DATA
                ),
                None,
                closed_at,
                None,
                None,
            )

        risk = abs(signal.entry_price - signal.stop_loss)
        entry_fee_r = self.commission_rate * signal.entry_price / risk
        if self.entry_mode == "MARKET_AT_SIGNAL":
            opened_at = signal.created_at
            post_entry_stream = stream
        else:
            entry_candle = stream[entry_index]
            opened_at = entry_candle.available_at
            post_entry_stream = stream[entry_index + 1:]
        if self.entry_mode == "LIMIT" and self._stop_touched(signal, entry_candle):
            exit_fee_r = self.commission_rate * signal.stop_loss / risk
            return self._result(
                signal,
                HTFReplayOutcome.ENTRY_BAR_STOP_AMBIGUITY,
                opened_at,
                opened_at,
                -1.0,
                entry_fee_r + exit_fee_r,
            )

        breakeven_active = False
        for candle in post_entry_stream:
            if breakeven_active and self._entry_touched(signal, candle):
                exit_fee_r = self.commission_rate * signal.entry_price / risk
                return self._result(
                    signal,
                    HTFReplayOutcome.BREAKEVEN_STOP,
                    opened_at,
                    candle.available_at,
                    0.0,
                    entry_fee_r + exit_fee_r,
                )
            stop = self._stop_touched(signal, candle)
            target = self._target_touched(signal, candle)
            if stop:
                exit_fee_r = self.commission_rate * signal.stop_loss / risk
                return self._result(
                    signal,
                    HTFReplayOutcome.STOP_LOSS,
                    opened_at,
                    candle.available_at,
                    -1.0,
                    entry_fee_r + exit_fee_r,
                )
            if target:
                exit_fee_r = self.commission_rate * signal.take_profit / risk
                return self._result(
                    signal,
                    HTFReplayOutcome.TAKE_PROFIT,
                    opened_at,
                    candle.available_at,
                    signal.risk_reward_ratio,
                    entry_fee_r + exit_fee_r,
                )
            if (
                self.breakeven_activation_r is not None
                and self._favorable_r(signal, candle) >= self.breakeven_activation_r
            ):
                # Activation is known only when this candle closes and can
                # therefore affect the next candle, never its own path.
                breakeven_active = True

        return self._result(
            signal,
            HTFReplayOutcome.CENSORED_END_OF_DATA,
            opened_at,
            stream[-1].available_at,
            None,
            None,
        )

    @staticmethod
    def _entry_touched(signal: TradeSignal, candle: Candlestick) -> bool:
        return (
            candle.low <= signal.entry_price
            if signal.side is SignalSide.BUY
            else candle.high >= signal.entry_price
        )

    @staticmethod
    def _stop_touched(signal: TradeSignal, candle: Candlestick) -> bool:
        return (
            candle.low <= signal.stop_loss
            if signal.side is SignalSide.BUY
            else candle.high >= signal.stop_loss
        )

    @staticmethod
    def _target_touched(signal: TradeSignal, candle: Candlestick) -> bool:
        return (
            candle.high >= signal.take_profit
            if signal.side is SignalSide.BUY
            else candle.low <= signal.take_profit
        )

    @staticmethod
    def _favorable_r(signal: TradeSignal, candle: Candlestick) -> float:
        risk = abs(signal.entry_price - signal.stop_loss)
        return (
            (candle.high - signal.entry_price) / risk
            if signal.side is SignalSide.BUY
            else (signal.entry_price - candle.low) / risk
        )

    @staticmethod
    def _result(signal, outcome, opened_at, closed_at, gross_r, fees_r):
        return HTFTradeReplayResult(
            signal_id=trade_signal_id(signal),
            symbol=signal.symbol,
            side=signal.side,
            structural_rr=signal.risk_reward_ratio,
            outcome=outcome,
            created_at=signal.created_at,
            opened_at=opened_at,
            closed_at=closed_at,
            gross_r=gross_r,
            fees_r=fees_r,
            net_r=(gross_r - fees_r if gross_r is not None and fees_r is not None else None),
            htf_trend_aligned=signal.htf_trend_aligned,
            htf_key_zone_aligned=signal.htf_key_zone_aligned,
        )
