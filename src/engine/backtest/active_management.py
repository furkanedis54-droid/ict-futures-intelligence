"""Causal 1m counterfactuals for active trade management."""

from __future__ import annotations

from collections import Counter
from math import inf
from statistics import mean

from core.domain import (
    Candlestick,
    ExitPlan,
    ManagedTradeResult,
    ManagementAction,
    SignalSide,
    TradeManagementPolicy,
    TradeManagementReport,
    TradeSignal,
)

from .partial_exits import PartialExitBacktester


class ActiveTradeManager:
    """Replay frozen entries with predeclared, non-retroactive management rules."""

    def __init__(self, *, commission_rate: float = 0.0004) -> None:
        if not 0 <= commission_rate < 1:
            raise ValueError("commission_rate must be in [0, 1)")
        self.commission_rate = float(commission_rate)

    def evaluate(
        self,
        signals: list[TradeSignal],
        plans: dict[tuple, ExitPlan],
        candles: list[Candlestick],
        policy: TradeManagementPolicy,
    ) -> TradeManagementReport:
        trades = []
        for signal in signals:
            plan = plans.get(PartialExitBacktester.signal_key(signal))
            if plan is None:
                raise ValueError("every signal must have an exit plan")
            PartialExitBacktester._validate_plan_matches_signal(signal, plan)
            result = self._simulate_trade(signal, plan, candles, policy)
            if result is not None:
                trades.append(result)
        return self.summarize(policy, trades)

    @staticmethod
    def summarize(policy, trades) -> TradeManagementReport:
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
        actions = Counter(action.value for trade in ordered for action in trade.actions)
        return TradeManagementReport(
            policy=policy,
            trades=ordered,
            expectancy_r=mean(values) if values else 0.0,
            gross_expectancy_r=mean(gross_values) if gross_values else 0.0,
            fee_drag_r=sum(trade.fees_r for trade in ordered),
            net_r=sum(values),
            max_drawdown_r=drawdown,
            win_rate=(sum(value > 0 for value in values) / len(values)) if values else 0.0,
            profit_factor=profit_factor,
            action_counts=dict(sorted(actions.items())),
        )

    def _simulate_trade(self, signal, plan, candles, policy):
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
        gross_r = 0.0
        fees_r = self.commission_rate * signal.entry_price / risk
        remaining = 1.0
        active_stop = signal.stop_loss
        pending_stop = None
        actions = []
        targets_hit = set()
        scaled = False

        if self._price_touched(signal, signal.stop_loss, entry_candle, favorable=False):
            gross_r -= 1.0
            fees_r += self._exit_fee_r(signal, signal.stop_loss, remaining)
            return self._result(signal, policy, entry_candle, entry_candle.available_at, gross_r, fees_r, actions, "ENTRY_BAR_STOP_AMBIGUITY")

        for candle in stream[entry_index + 1:]:
            if pending_stop is not None:
                active_stop = pending_stop
                pending_stop = None

            # A stop has conservative priority when a 1m candle spans both paths.
            if self._price_touched(signal, active_stop, candle, favorable=False):
                stop_r = self._r_at_price(signal, active_stop)
                gross_r += stop_r * remaining
                fees_r += self._exit_fee_r(signal, active_stop, remaining)
                reason = "STOP_LOSS" if active_stop == signal.stop_loss else "MANAGED_STOP"
                return self._result(signal, policy, candle, entry_candle.available_at, gross_r, fees_r, actions, reason)

            high_water_r = self._favorable_r(signal, candle)

            if (
                policy is TradeManagementPolicy.SCALE_50_AT_1R_THEN_BREAKEVEN
                and not scaled
                and high_water_r >= 1.0
            ):
                scale_price = self._price_at_r(signal, 1.0)
                gross_r += 0.5
                fees_r += self._exit_fee_r(signal, scale_price, 0.5)
                remaining -= 0.5
                scaled = True
                actions.append(ManagementAction.SCALE_OUT_1R)
                actions.append(ManagementAction.ARM_BREAKEVEN_NEXT_BAR)
                pending_stop = signal.entry_price

            # In the scale-out variant the legacy structural target is the sole
            # target for the remainder. Other policies retain the frozen plan.
            targets = (
                tuple(target for target in plan.targets if target.source_reference == "trade-signal:take_profit")
                if policy is TradeManagementPolicy.SCALE_50_AT_1R_THEN_BREAKEVEN
                else plan.targets
            )
            for target in targets:
                if target.target_type in targets_hit:
                    continue
                if self._price_touched(signal, target.price, candle, favorable=True):
                    fraction = min(remaining, target.allocation_fraction)
                    if policy is TradeManagementPolicy.SCALE_50_AT_1R_THEN_BREAKEVEN:
                        fraction = remaining
                    gross_r += target.expected_r * fraction
                    fees_r += self._exit_fee_r(signal, target.price, fraction)
                    remaining -= fraction
                    targets_hit.add(target.target_type)
            if remaining <= 1e-12:
                return self._result(signal, policy, candle, entry_candle.available_at, gross_r, fees_r, actions, "ALL_TARGETS_FILLED")

            if policy is TradeManagementPolicy.BREAKEVEN_AFTER_1R and high_water_r >= 1.0 and active_stop != signal.entry_price:
                pending_stop = signal.entry_price
                actions.append(ManagementAction.ARM_BREAKEVEN_NEXT_BAR)
            elif policy is TradeManagementPolicy.LOCK_1R_AFTER_1_5R:
                if high_water_r >= 1.5 and self._r_at_price(signal, active_stop) < 1.0:
                    pending_stop = self._price_at_r(signal, 1.0)
                    actions.append(ManagementAction.ARM_LOCKED_1R_NEXT_BAR)
                elif high_water_r >= 1.0 and self._r_at_price(signal, active_stop) < 0.0:
                    pending_stop = signal.entry_price
                    actions.append(ManagementAction.ARM_BREAKEVEN_NEXT_BAR)

        last = stream[-1]
        terminal_r = self._r_at_price(signal, last.close)
        gross_r += terminal_r * remaining
        fees_r += self._exit_fee_r(signal, last.close, remaining)
        return self._result(signal, policy, last, entry_candle.available_at, gross_r, fees_r, actions, "END_OF_DATA")

    def _result(self, signal, policy, candle, opened_at, gross_r, fees_r, actions, reason):
        return ManagedTradeResult(
            signal_id=PartialExitBacktester.signal_id(signal),
            policy=policy,
            opened_at=opened_at,
            closed_at=candle.available_at,
            realized_r=gross_r - fees_r,
            gross_r=gross_r,
            fees_r=fees_r,
            exit_reason=reason,
            actions=tuple(actions),
        )

    def _exit_fee_r(self, signal, price, fraction):
        return self.commission_rate * price / abs(signal.entry_price - signal.stop_loss) * fraction

    @staticmethod
    def _entry_touched(signal, candle):
        return candle.low <= signal.entry_price if signal.side is SignalSide.BUY else candle.high >= signal.entry_price

    @staticmethod
    def _price_touched(signal, price, candle, *, favorable):
        if favorable:
            return candle.high >= price if signal.side is SignalSide.BUY else candle.low <= price
        return candle.low <= price if signal.side is SignalSide.BUY else candle.high >= price

    @staticmethod
    def _favorable_r(signal, candle):
        price = candle.high if signal.side is SignalSide.BUY else candle.low
        return ActiveTradeManager._r_at_price(signal, price)

    @staticmethod
    def _r_at_price(signal, price):
        risk = abs(signal.entry_price - signal.stop_loss)
        return (price - signal.entry_price) / risk if signal.side is SignalSide.BUY else (signal.entry_price - price) / risk

    @staticmethod
    def _price_at_r(signal, multiple):
        risk = abs(signal.entry_price - signal.stop_loss)
        return signal.entry_price + risk * multiple if signal.side is SignalSide.BUY else signal.entry_price - risk * multiple
