"""Human-readable and JSON-safe backtest result formatting."""

import os
import sys

# Ensure repository root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from dataclasses import asdict
from datetime import datetime
import json
from math import isfinite
from typing import Any

from core.domain import BacktestResult


def format_result(result: BacktestResult) -> str:
    """Return a compact text report suitable for a terminal."""
    metrics = result.metrics
    curve = result.equity_curve
    if curve:
        first_equity = curve[0].equity
        last_equity = curve[-1].equity
        curve_summary = (
            f"points={len(curve)}, start={first_equity:.2f}, "
            f"end={last_equity:.2f}"
        )
    else:
        curve_summary = "points=0, start=n/a, end=n/a"
    return "\n".join(
        [
            "Backtest Performance",
            "--------------------",
            f"Total Trades   : {metrics.total_trades}",
            f"Win Rate       : {metrics.win_rate:.4f}",
            f"Profit Factor  : {_number(metrics.profit_factor)}",
            f"Net Profit     : {_number(metrics.net_profit)}",
            f"Max Drawdown   : {_number(metrics.max_drawdown_amount)} "
            f"({_metrics_pct(metrics.max_drawdown_pct)})",
            f"Sharpe Ratio   : {_number(metrics.sharpe_ratio)}",
            f"Sortino Ratio  : {_number(metrics.sortino_ratio)}",
            f"Expectancy (R) : {_number(metrics.expectancy_r)}",
            f"Equity Curve   : {curve_summary}",
        ]
    )


def result_to_dict(result: BacktestResult) -> dict[str, Any]:
    """Convert a result into deterministic JSON-compatible primitives."""
    metrics = asdict(result.metrics)
    return {
        "metrics": {key: _json_value(value) for key, value in metrics.items()},
        "equity_curve": [
            {
                "timestamp": state.timestamp.isoformat(),
                "balance": state.balance,
                "equity": state.equity,
                "free_margin": state.free_margin,
                "open_positions": len(state.open_positions),
            }
            for state in result.equity_curve
        ],
        "executed_trades": len(result.executed_trades),
        "generated_signals": len(result.generated_signals),
    }


def result_to_json(result: BacktestResult) -> str:
    return json.dumps(result_to_dict(result), indent=2, sort_keys=True)


def print_result(result: BacktestResult) -> None:
    print(format_result(result))


def _number(value: float) -> str:
    return str(value) if not isfinite(value) else f"{value:.6f}"


def _metrics_pct(value: float) -> str:
    return f"{value * 100:.4f}%"


def _json_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, float) and not isfinite(value):
        return str(value)
    return value
