"""Deterministic performance metric calculations."""

from math import sqrt
from statistics import mean, pvariance
from typing import List

from core.domain import PerformanceMetrics, PortfolioState, Position, PositionStatus


def compute_metrics(
    equity_curve: List[PortfolioState],
    positions: List[Position],
) -> PerformanceMetrics:
    """Compute metrics without random sampling, annualization, or hidden data."""
    total = len(positions)
    winners = [position for position in positions if position.realized_pnl > 0]
    losers = [position for position in positions if position.realized_pnl < 0]
    gross_profit = sum(position.realized_pnl for position in winners)
    gross_loss = sum(-position.realized_pnl for position in losers)
    if gross_loss == 0.0:
        profit_factor = float("inf") if gross_profit > 0.0 else 0.0
    else:
        profit_factor = gross_profit / gross_loss
    net_profit = sum(position.realized_pnl for position in positions)

    peak = None
    max_drawdown = 0.0
    max_drawdown_pct = 0.0
    for state in equity_curve:
        peak = state.equity if peak is None else max(peak, state.equity)
        drawdown = peak - state.equity
        if drawdown > max_drawdown:
            max_drawdown = drawdown
        if peak and drawdown / peak > max_drawdown_pct:
            max_drawdown_pct = drawdown / peak

    returns = [
        (current.equity - previous.equity) / previous.equity
        for previous, current in zip(equity_curve, equity_curve[1:])
        if previous.equity != 0.0
    ]
    sharpe_ratio = _ratio(mean(returns), pvariance(returns) ** 0.5) if returns else 0.0
    downside = [min(value, 0.0) for value in returns]
    downside_deviation = (
        sum(value * value for value in downside) / len(downside)
    ) ** 0.5 if downside else 0.0
    sortino_ratio = _ratio(mean(returns), downside_deviation) if returns else 0.0

    closed_r = [
        position.realized_pnl / (abs(position.entry_price - position.stop_loss) * position.size)
        for position in positions
        if position.status is PositionStatus.CLOSED
    ]
    expectancy_r = mean(closed_r) if closed_r else 0.0
    return PerformanceMetrics(
        total_trades=total,
        winning_trades=len(winners),
        losing_trades=len(losers),
        win_rate=len(winners) / total if total else 0.0,
        profit_factor=profit_factor,
        net_profit=net_profit,
        max_drawdown_amount=max_drawdown,
        max_drawdown_pct=max_drawdown_pct,
        sharpe_ratio=sharpe_ratio,
        sortino_ratio=sortino_ratio,
        expectancy_r=expectancy_r,
    )


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator > 0.0 else 0.0
