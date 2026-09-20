"""Causal one-minute replay for entry ordering and MFE/MAE diagnostics."""

from __future__ import annotations

from statistics import median

from core.domain import (
    Candlestick,
    EntryPathAudit,
    IntrabarOutcome,
    SignalSide,
    StopPathClass,
    TradeSignal,
)


class IntrabarPathAuditor:
    """Audit a frozen signal without changing its decision or exit policy."""

    def __init__(
        self,
        *,
        noise_lookback_bars: int = 60,
        fast_stop_minutes: int = 15,
        useful_mfe_r: float = 1.0,
        minimum_mfe_r: float = 0.5,
    ) -> None:
        if noise_lookback_bars <= 0 or fast_stop_minutes <= 0:
            raise ValueError("lookback and fast-stop window must be positive")
        if not 0 < minimum_mfe_r <= useful_mfe_r:
            raise ValueError("MFE thresholds must be positive and ordered")
        self.noise_lookback_bars = noise_lookback_bars
        self.fast_stop_minutes = fast_stop_minutes
        self.useful_mfe_r = useful_mfe_r
        self.minimum_mfe_r = minimum_mfe_r

    def audit(
        self,
        signal: TradeSignal,
        one_minute_candles: list[Candlestick],
        *,
        signal_id: str,
    ) -> EntryPathAudit:
        if any(
            candle.symbol != signal.symbol or candle.timeframe != "1m"
            for candle in one_minute_candles
        ):
            raise ValueError("intrabar audit requires one symbol of 1m candles")
        risk = abs(signal.entry_price - signal.stop_loss)
        prior = [
            candle for candle in one_minute_candles
            if candle.available_at <= signal.created_at
        ][-self.noise_lookback_bars :]
        prior_ranges = [candle.high - candle.low for candle in prior]
        median_range = median(prior_ranges) if prior_ranges else None
        noise_ratio = (
            risk / median_range
            if median_range is not None and median_range > 0
            else None
        )
        stream = [
            candle for candle in one_minute_candles
            if candle.available_at > signal.created_at
        ]
        entry_index = next(
            (
                index for index, candle in enumerate(stream)
                if self._entry_touched(signal, candle)
            ),
            None,
        )
        target_before_entry = any(
            self._target_touched(signal, candle)
            for candle in stream[: entry_index or 0]
        )
        if entry_index is None:
            return self._result(
                signal,
                signal_id,
                None,
                None,
                IntrabarOutcome.NO_FILL,
                StopPathClass.NO_FILL,
                0.0,
                0.0,
                0.0,
                None,
                risk,
                median_range,
                noise_ratio,
                target_before_entry,
                0,
            )

        entry_candle = stream[entry_index]
        observed = 1
        mfe_r = self._favorable(signal, entry_candle) / risk
        mae_r = self._adverse(signal, entry_candle) / risk
        if self._stop_touched(signal, entry_candle):
            return self._result(
                signal,
                signal_id,
                entry_candle.available_at,
                entry_candle.available_at,
                IntrabarOutcome.ENTRY_BAR_STOP_AMBIGUITY,
                StopPathClass.UNRESOLVED_INTRAMINUTE,
                mfe_r,
                mae_r,
                0.0,
                0,
                risk,
                median_range,
                noise_ratio,
                target_before_entry,
                observed,
            )

        pre_exit_mfe_r = mfe_r
        for candle in stream[entry_index + 1 :]:
            observed += 1
            stop_touched = self._stop_touched(signal, candle)
            target_touched = self._target_touched(signal, candle)
            current_mfe_r = self._favorable(signal, candle) / risk
            current_mae_r = self._adverse(signal, candle) / risk
            if stop_touched or target_touched:
                mfe_r = max(mfe_r, current_mfe_r)
                mae_r = max(mae_r, current_mae_r)
                minutes = int(
                    (candle.available_at - entry_candle.available_at).total_seconds()
                    // 60
                )
                if stop_touched:
                    path_class = self._stop_class(minutes, pre_exit_mfe_r)
                    outcome = IntrabarOutcome.STOP_LOSS
                else:
                    path_class = StopPathClass.TARGET_REACHED
                    outcome = IntrabarOutcome.STRUCTURAL_TARGET
                return self._result(
                    signal,
                    signal_id,
                    entry_candle.available_at,
                    candle.available_at,
                    outcome,
                    path_class,
                    mfe_r,
                    mae_r,
                    pre_exit_mfe_r,
                    minutes,
                    risk,
                    median_range,
                    noise_ratio,
                    target_before_entry,
                    observed,
                )
            mfe_r = max(mfe_r, current_mfe_r)
            mae_r = max(mae_r, current_mae_r)
            pre_exit_mfe_r = mfe_r

        return self._result(
            signal,
            signal_id,
            entry_candle.available_at,
            stream[-1].available_at,
            IntrabarOutcome.END_OF_DATA,
            StopPathClass.END_OF_DATA,
            mfe_r,
            mae_r,
            pre_exit_mfe_r,
            int((stream[-1].available_at - entry_candle.available_at).total_seconds() // 60),
            risk,
            median_range,
            noise_ratio,
            target_before_entry,
            observed,
        )

    def _stop_class(self, minutes: int, pre_exit_mfe_r: float) -> StopPathClass:
        if minutes <= self.fast_stop_minutes and pre_exit_mfe_r < self.minimum_mfe_r:
            return StopPathClass.FAST_STOP_NO_MFE
        if pre_exit_mfe_r >= self.useful_mfe_r:
            return StopPathClass.STOP_AFTER_USEFUL_MFE
        return StopPathClass.STOP_AFTER_LOW_MFE

    @staticmethod
    def _entry_touched(signal, candle) -> bool:
        return candle.low <= signal.entry_price if signal.side is SignalSide.BUY else candle.high >= signal.entry_price

    @staticmethod
    def _stop_touched(signal, candle) -> bool:
        return candle.low <= signal.stop_loss if signal.side is SignalSide.BUY else candle.high >= signal.stop_loss

    @staticmethod
    def _target_touched(signal, candle) -> bool:
        return candle.high >= signal.take_profit if signal.side is SignalSide.BUY else candle.low <= signal.take_profit

    @staticmethod
    def _favorable(signal, candle) -> float:
        return max(0.0, candle.high - signal.entry_price) if signal.side is SignalSide.BUY else max(0.0, signal.entry_price - candle.low)

    @staticmethod
    def _adverse(signal, candle) -> float:
        return max(0.0, signal.entry_price - candle.low) if signal.side is SignalSide.BUY else max(0.0, candle.high - signal.entry_price)

    @staticmethod
    def _result(
        signal,
        signal_id,
        entry_time,
        exit_time,
        outcome,
        path_class,
        mfe_r,
        mae_r,
        pre_exit_mfe_r,
        minutes_to_exit,
        risk,
        median_range,
        noise_ratio,
        target_before_entry,
        observed,
    ) -> EntryPathAudit:
        return EntryPathAudit(
            signal_id=signal_id,
            decision_time=signal.created_at,
            entry_time=entry_time,
            exit_time=exit_time,
            outcome=outcome,
            path_class=path_class,
            mfe_r=mfe_r,
            mae_r=mae_r,
            pre_exit_mfe_r=pre_exit_mfe_r,
            minutes_to_entry=(
                int((entry_time - signal.created_at).total_seconds() // 60)
                if entry_time is not None
                else None
            ),
            minutes_to_exit=minutes_to_exit,
            stop_distance=abs(signal.entry_price - signal.stop_loss),
            median_prior_1m_range=median_range,
            stop_to_noise_ratio=noise_ratio,
            target_seen_before_entry=target_before_entry,
            one_minute_bars_observed=observed,
        )
