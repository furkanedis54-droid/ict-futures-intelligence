"""Conservative MFE/MAE diagnostics for HTF replay results."""

from __future__ import annotations

from core.domain import (
    Candlestick,
    HTFEntryPathAudit,
    HTFTradeReplayResult,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)


class HTFEntryPathAuditor:
    """Measure only complete bars strictly between fill and exit bars."""

    def audit(
        self,
        signal: TradeSignal,
        result: HTFTradeReplayResult,
        candles: list[Candlestick],
    ) -> HTFEntryPathAudit:
        if result.signal_id != self._signal_id(signal):
            raise ValueError("replay result must match signal")
        if result.opened_at is None:
            raise ValueError("entry-path audit requires a filled signal")
        risk = abs(signal.entry_price - signal.stop_loss)
        complete_path = [
            candle for candle in candles
            if candle.symbol == signal.symbol
            and candle.timeframe == signal.timeframe
            and candle.available_at > result.opened_at
            and candle.available_at < result.closed_at
        ]
        favorable = [0.0]
        adverse = [0.0]
        for candle in complete_path:
            if signal.side is SignalSide.BUY:
                favorable.append((candle.high - signal.entry_price) / risk)
                adverse.append((signal.entry_price - candle.low) / risk)
            else:
                favorable.append((signal.entry_price - candle.low) / risk)
                adverse.append((candle.high - signal.entry_price) / risk)
        mfe = max(0.0, max(favorable))
        mae = max(0.0, max(adverse))
        return HTFEntryPathAudit(
            signal_id=result.signal_id,
            symbol=signal.symbol,
            outcome=result.outcome,
            opened_at=result.opened_at,
            closed_at=result.closed_at,
            time_to_fill_hours=(result.opened_at - signal.created_at).total_seconds() / 3600,
            holding_hours=(result.closed_at - result.opened_at).total_seconds() / 3600,
            pre_exit_mfe_r=mfe,
            pre_exit_mae_r=mae,
            reached_0_5r_before_exit=mfe >= 0.5,
            reached_1r_before_exit=mfe >= 1.0,
            reached_1_5r_before_exit=mfe >= 1.5,
        )

    @staticmethod
    def _signal_id(signal: TradeSignal) -> str:
        return trade_signal_id(signal)
