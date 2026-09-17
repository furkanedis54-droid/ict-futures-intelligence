"""Immutable backtest result and deterministic performance contracts."""

from dataclasses import dataclass
from math import isfinite, isinf
from typing import Tuple

from .portfolio import PortfolioState, Position
from .signal import TradeSignal


@dataclass(frozen=True, slots=True)
class PerformanceMetrics:
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    profit_factor: float
    net_profit: float
    max_drawdown_amount: float
    max_drawdown_pct: float
    sharpe_ratio: float
    sortino_ratio: float
    expectancy_r: float

    def __post_init__(self) -> None:
        counts = (self.total_trades, self.winning_trades, self.losing_trades)
        if any(not isinstance(value, int) or isinstance(value, bool) for value in counts):
            raise TypeError("trade counts must be integers")
        if any(value < 0 for value in counts):
            raise ValueError("trade counts cannot be negative")
        if self.winning_trades + self.losing_trades > self.total_trades:
            raise ValueError("winning and losing trades exceed total trades")
        if not 0.0 <= self.win_rate <= 1.0 or not isfinite(self.win_rate):
            raise ValueError("win_rate must be between 0 and 1")
        if not (self.profit_factor >= 0.0 and (isfinite(self.profit_factor) or isinf(self.profit_factor))):
            raise ValueError("profit_factor must be non-negative")
        values = (
            self.net_profit,
            self.max_drawdown_amount,
            self.max_drawdown_pct,
            self.sharpe_ratio,
            self.sortino_ratio,
            self.expectancy_r,
        )
        if any(not isfinite(value) for value in values):
            raise ValueError("performance metrics must be finite")
        if self.max_drawdown_amount < 0 or self.max_drawdown_pct < 0:
            raise ValueError("drawdown metrics cannot be negative")


@dataclass(frozen=True, slots=True)
class BacktestResult:
    metrics: PerformanceMetrics
    equity_curve: Tuple[PortfolioState, ...]
    executed_trades: Tuple[Position, ...]
    generated_signals: Tuple[TradeSignal, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.metrics, PerformanceMetrics):
            raise TypeError("metrics must be PerformanceMetrics")
        if not isinstance(self.equity_curve, tuple):
            raise TypeError("equity_curve must be a tuple")
        if not isinstance(self.executed_trades, tuple):
            raise TypeError("executed_trades must be a tuple")
        if not isinstance(self.generated_signals, tuple):
            raise TypeError("generated_signals must be a tuple")
        if any(not isinstance(item, PortfolioState) for item in self.equity_curve):
            raise TypeError("equity_curve must contain PortfolioState values")
        if any(not isinstance(item, Position) for item in self.executed_trades):
            raise TypeError("executed_trades must contain Position values")
        if any(not isinstance(item, TradeSignal) for item in self.generated_signals):
            raise TypeError("generated_signals must contain TradeSignal values")
