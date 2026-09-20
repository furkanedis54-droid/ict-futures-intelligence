"""Closed-candle portfolio and position tracking for deterministic backtests."""

from dataclasses import replace
from datetime import datetime, timedelta
from math import isfinite
from typing import List, Tuple

from core.domain import (
    Candlestick,
    Order,
    OrderStatus,
    PortfolioState,
    Position,
    PositionSide,
    PositionStatus,
    SignalSide,
)
from data.validation import DataValidator


class PortfolioTracker:
    """Track positions and immutable valuation snapshots without wall-clock time."""

    def __init__(
        self,
        initial_balance: float = 10000.0,
        risk_per_trade_pct: float = 0.01,
    ) -> None:
        if not isfinite(initial_balance) or initial_balance <= 0:
            raise ValueError("initial_balance must be finite and positive")
        if not isfinite(risk_per_trade_pct) or not 0.0 < risk_per_trade_pct <= 1.0:
            raise ValueError("risk_per_trade_pct must be in (0.0, 1.0]")
        self._initial_balance = initial_balance
        self._balance = initial_balance
        self._risk_per_trade_pct = risk_per_trade_pct
        self._open_positions: List[Position] = []
        self._position_ids: set[str] = set()
        self._history: List[PortfolioState] = []
        self._marks: dict[str, float] = {}
        self._all_positions: List[Position] = []

    def open_position(self, order: Order, candle: Candlestick) -> Position:
        if order.status is not OrderStatus.FILLED:
            raise ValueError("position requires a FILLED order")
        if order.filled_at is None or order.fill_price is None:
            raise ValueError("filled order must contain fill data")
        if order.symbol != candle.symbol:
            raise ValueError("candle symbol must match order symbol")
        if candle.available_at < order.filled_at:
            raise ValueError("position cannot open before order fill availability")
        if order.order_id in self._position_ids:
            raise ValueError("order has already opened a position")

        stop_distance = abs(order.fill_price - order.stop_loss)
        if stop_distance <= 0:
            raise ValueError("order stop distance must be positive")
        risk_budget = self._balance * self._risk_per_trade_pct
        size = risk_budget / stop_distance
        if not isfinite(size) or size <= 0:
            raise ValueError("calculated position size must be finite and positive")
        position = Position(
            position_id=order.order_id,
            symbol=order.symbol,
            side=(
                PositionSide.LONG
                if order.side is SignalSide.BUY
                else PositionSide.SHORT
            ),
            entry_price=order.fill_price,
            size=size,
            stop_loss=order.stop_loss,
            take_profit=order.take_profit,
            opened_at=order.filled_at,
        )
        self._open_positions.append(position)
        self._all_positions.append(position)
        self._position_ids.add(order.order_id)
        return position

    def update_portfolio(self, candle: Candlestick) -> PortfolioState:
        validation = DataValidator().validate_candlesticks([candle])
        if not validation.is_valid:
            raise ValueError(f"invalid candle: {validation.error_type}")
        if self._history and candle.available_at <= self._history[-1].timestamp:
            raise ValueError("portfolio candles must advance strictly in time")
        self._marks[candle.symbol] = candle.close

        remaining: List[Position] = []
        for position in self._open_positions:
            if position.symbol != candle.symbol:
                remaining.append(position)
                continue
            if candle.event_time < position.opened_at:
                remaining.append(position)
                continue
            stop_touched = (
                position.side is PositionSide.LONG
                and candle.low <= position.stop_loss
            ) or (
                position.side is PositionSide.SHORT
                and candle.high >= position.stop_loss
            )
            target_touched = (
                position.side is PositionSide.LONG
                and candle.high >= position.take_profit
            ) or (
                position.side is PositionSide.SHORT
                and candle.low <= position.take_profit
            )
            if stop_touched or target_touched:
                exit_price = position.stop_loss if stop_touched else position.take_profit
                pnl = (
                    (exit_price - position.entry_price) * position.size
                    if position.side is PositionSide.LONG
                    else (position.entry_price - exit_price) * position.size
                )
                closed = replace(
                    position,
                    status=PositionStatus.CLOSED,
                    closed_at=candle.available_at,
                    exit_price=exit_price,
                    realized_pnl=pnl,
                )
                self._balance += pnl
                position_index = self._all_positions.index(position)
                self._all_positions[position_index] = closed
                continue
            remaining.append(position)
        self._open_positions = remaining

        unrealized = sum(
            (
                (self._marks.get(position.symbol, position.entry_price) - position.entry_price)
                * position.size
                if position.side is PositionSide.LONG
                else (position.entry_price - self._marks.get(position.symbol, position.entry_price))
                * position.size
            )
            for position in self._open_positions
        )
        margin_used = sum(
            position.entry_price * position.size
            for position in self._open_positions
        )
        state = PortfolioState(
            timestamp=candle.available_at,
            balance=self._balance,
            equity=self._balance + unrealized,
            free_margin=max(0.0, self._balance - margin_used),
            open_positions=tuple(self._open_positions),
        )
        self._history.append(state)
        return state

    def close_position_on_entry_bar(
        self,
        position: Position,
        candle: Candlestick,
    ) -> Position:
        """Conservatively realize a stop touched on the ambiguous fill bar."""
        if position not in self._open_positions:
            raise ValueError("position must be open")
        if position.opened_at != candle.available_at:
            raise ValueError("entry-bar close must use the fill candle")
        pnl = -abs(position.entry_price - position.stop_loss) * position.size
        closed = replace(
            position,
            status=PositionStatus.CLOSED,
            closed_at=candle.available_at,
            exit_price=position.stop_loss,
            realized_pnl=pnl,
        )
        self._balance += pnl
        self._open_positions.remove(position)
        position_index = self._all_positions.index(position)
        self._all_positions[position_index] = closed
        if self._history and self._history[-1].timestamp == candle.available_at:
            prior = self._history[-1]
            self._history[-1] = replace(
                prior,
                balance=self._balance,
                equity=self._balance,
                free_margin=max(0.0, self._balance),
                open_positions=tuple(self._open_positions),
            )
        return closed

    @property
    def history(self) -> Tuple[PortfolioState, ...]:
        return tuple(self._history)

    @property
    def positions(self) -> Tuple[Position, ...]:
        """All positions in deterministic opening order, including closed ones."""
        return tuple(self._all_positions)

    @property
    def open_positions(self) -> Tuple[Position, ...]:
        """Currently open positions, exposed as an immutable snapshot."""
        return tuple(self._open_positions)
