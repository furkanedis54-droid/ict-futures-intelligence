"""Conservative counterfactual simulation of immutable partial exit plans."""

from __future__ import annotations

from collections import Counter
from math import inf
from statistics import mean

from core.domain import (
    Candlestick,
    ExitPlan,
    ExitPolicyReport,
    ExitTradeResult,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)


class PartialExitBacktester:
    """Evaluate frozen entries across exit policies without changing production."""

    def __init__(self, *, commission_rate: float = 0.0004) -> None:
        if not 0 <= commission_rate < 1:
            raise ValueError("commission_rate must be in [0, 1)")
        self.commission_rate = float(commission_rate)

    def evaluate(
        self,
        signals: list[TradeSignal],
        plans: dict[tuple, ExitPlan],
        candles: list[Candlestick],
    ) -> ExitPolicyReport:
        trades = []
        policy = next(iter(plans.values())).policy if plans else None
        if policy is None:
            raise ValueError("at least one exit plan is required")
        for signal in signals:
            plan = plans.get(self.signal_key(signal))
            if plan is None:
                raise ValueError("every signal must have an exit plan")
            self._validate_plan_matches_signal(signal, plan)
            if plan.policy is not policy:
                raise ValueError("plans must use one exit policy")
            result = self._simulate_trade(signal, plan, candles)
            if result is not None:
                trades.append(result)
        return self.summarize(policy, trades)

    @staticmethod
    def summarize(policy, trades) -> ExitPolicyReport:
        """Aggregate a fixed trade population, including chronological subsets."""
        ordered = tuple(sorted(trades, key=lambda item: (item.closed_at, item.signal_id)))
        values = [trade.realized_r for trade in ordered]
        gross_values = [trade.gross_r for trade in ordered]
        gross_profit = sum(value for value in values if value > 0)
        gross_loss = sum(-value for value in values if value < 0)
        profit_factor = gross_profit / gross_loss if gross_loss else (inf if gross_profit else 0.0)
        if profit_factor == inf:
            profit_factor = 1_000_000_000.0
        equity = peak = drawdown = 0.0
        for value in values:
            equity += value
            peak = max(peak, equity)
            drawdown = max(drawdown, peak - equity)
        hit_counts = Counter(
            target.value for trade in ordered for target in trade.targets_hit
        )
        return ExitPolicyReport(
            policy=policy,
            trades=ordered,
            expectancy_r=mean(values) if values else 0.0,
            gross_expectancy_r=mean(gross_values) if gross_values else 0.0,
            fee_drag_r=sum(trade.fees_r for trade in ordered),
            net_r=sum(values),
            max_drawdown_r=drawdown,
            win_rate=(sum(value > 0 for value in values) / len(values)) if values else 0.0,
            profit_factor=profit_factor,
            target_hits=dict(sorted(hit_counts.items())),
        )

    def _simulate_trade(self, signal, plan, candles):
        stream = [
            candle for candle in candles
            if candle.symbol == signal.symbol
            and candle.available_at > signal.created_at
            and candle.event_time >= signal.created_at
        ]
        entry_index = next(
            (index for index, candle in enumerate(stream) if self._entry_touched(signal, candle)),
            None,
        )
        if entry_index is None:
            return None
        entry_candle = stream[entry_index]
        risk = abs(signal.entry_price - signal.stop_loss)
        entry_fee_r = self.commission_rate * signal.entry_price / risk
        gross_r = 0.0
        fees_r = entry_fee_r
        remaining = 1.0
        targets_hit = []

        # With OHLC data the path inside the entry candle is unknowable. A
        # simultaneous stop is charged conservatively; targets are never
        # credited on that candle because they may have occurred before entry.
        if self._stop_touched(signal, entry_candle):
            gross_r -= remaining
            fees_r += self._exit_fee_r(signal, signal.stop_loss, remaining)
            return self._result(signal, plan, entry_candle, entry_candle.available_at, gross_r, fees_r, targets_hit, "ENTRY_BAR_STOP_AMBIGUITY")

        for candle in stream[entry_index + 1:]:
            if self._stop_touched(signal, candle):
                gross_r -= remaining
                fees_r += self._exit_fee_r(signal, signal.stop_loss, remaining)
                return self._result(signal, plan, candle, entry_candle.available_at, gross_r, fees_r, targets_hit, "STOP_LOSS")
            for target in plan.targets:
                if target.target_type in targets_hit:
                    continue
                if self._target_touched(signal, target.price, candle):
                    fraction = min(remaining, target.allocation_fraction)
                    gross_r += target.expected_r * fraction
                    fees_r += self._exit_fee_r(signal, target.price, fraction)
                    remaining -= fraction
                    targets_hit.append(target.target_type)
            if remaining <= 1e-12:
                return self._result(signal, plan, candle, entry_candle.available_at, gross_r, fees_r, targets_hit, "ALL_TARGETS_FILLED")

        last = stream[-1]
        terminal_r = (
            (last.close - signal.entry_price) / risk
            if signal.side is SignalSide.BUY
            else (signal.entry_price - last.close) / risk
        )
        gross_r += terminal_r * remaining
        fees_r += self._exit_fee_r(signal, last.close, remaining)
        return self._result(signal, plan, last, entry_candle.available_at, gross_r, fees_r, targets_hit, "END_OF_DATA")

    def _result(self, signal, plan, candle, opened_at, gross_r, fees_r, targets_hit, reason):
        return ExitTradeResult(
            signal_id=self.signal_id(signal),
            policy=plan.policy,
            opened_at=opened_at,
            closed_at=candle.available_at,
            realized_r=gross_r - fees_r,
            gross_r=gross_r,
            fees_r=fees_r,
            targets_hit=tuple(targets_hit),
            exit_reason=reason,
        )

    def _exit_fee_r(self, signal, price, fraction):
        risk = abs(signal.entry_price - signal.stop_loss)
        return self.commission_rate * price / risk * fraction

    @staticmethod
    def _entry_touched(signal, candle):
        return candle.low <= signal.entry_price if signal.side is SignalSide.BUY else candle.high >= signal.entry_price

    @staticmethod
    def _stop_touched(signal, candle):
        return candle.low <= signal.stop_loss if signal.side is SignalSide.BUY else candle.high >= signal.stop_loss

    @staticmethod
    def _target_touched(signal, price, candle):
        return candle.high >= price if signal.side is SignalSide.BUY else candle.low <= price

    @staticmethod
    def signal_id(signal):
        return trade_signal_id(signal)

    @staticmethod
    def signal_key(signal):
        return (
            signal.symbol,
            signal.timeframe,
            signal.side.value,
            signal.created_at,
            signal.entry_price,
            signal.stop_loss,
            signal.take_profit,
            signal.setup_type,
        )

    @staticmethod
    def _validate_plan_matches_signal(signal, plan):
        if (
            plan.symbol != signal.symbol
            or plan.timeframe != signal.timeframe
            or plan.side is not signal.side
            or plan.created_at != signal.created_at
            or plan.entry_price != signal.entry_price
            or plan.stop_loss != signal.stop_loss
        ):
            raise ValueError("exit plan must match its frozen signal")
