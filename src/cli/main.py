"""Command-line entry point for deterministic candle backtests."""

import os
import sys

# Ensure repository root is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Optional

from core.domain import Candlestick, BacktestResult
from engine.backtest import DeterministicBacktestEngine, ExecutionEngine

try:
    from .formatter import print_result, result_to_json
except ImportError:  # Supports direct ``python src/cli/main.py`` execution.
    from cli.formatter import print_result, result_to_json


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ict-backtest",
        description="Run a deterministic ICT futures candle backtest.",
    )
    parser.add_argument("--data-path", required=True, help="CSV or JSON OHLCV path")
    parser.add_argument("--htf-data-path", help="Optional HTF CSV or JSON path")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--timeframe", default="1h")
    parser.add_argument("--htf-timeframe", default="4h")
    parser.add_argument(
        "--require-htf",
        "--htf-require",
        dest="require_htf",
        action="store_true",
        help="Require HTF trend alignment when HTF data is supplied (default).",
    )
    parser.add_argument(
        "--no-require-htf",
        "--no-htf-require",
        dest="require_htf",
        action="store_false",
        help="Keep LTF signals even when HTF trend alignment is absent.",
    )
    parser.set_defaults(require_htf=True)
    parser.add_argument("--initial-balance", type=float, default=10000.0)
    parser.add_argument("--risk-pct", type=float, default=0.01)
    parser.add_argument("--swing-left", type=int, default=2)
    parser.add_argument("--swing-right", type=int, default=2)
    parser.add_argument("--liquidity-lookback", type=int, default=50)
    parser.add_argument("--po3-lookback", type=int, default=20)
    parser.add_argument("--min-rr", type=float, default=1.5)
    parser.add_argument("--min-stop-ticks", type=float, default=3.0)
    parser.add_argument("--commission-rate", type=float, default=0.0004)
    parser.add_argument("--slippage-pct", type=float, default=0.0)
    parser.add_argument("--max-stop-cost-r", type=float, default=1.0)
    parser.add_argument("--min-net-reward-r", type=float, default=1.0)
    parser.add_argument("--price-step", help="Optional venue tick size for stop guard")
    parser.add_argument("--output-json", help="Optional JSON report output path")
    return parser


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    return create_parser().parse_args(argv)


def run_from_args(args: argparse.Namespace) -> BacktestResult:
    candles = load_candles(
        Path(args.data_path),
        symbol=args.symbol,
        timeframe=args.timeframe,
    )
    htf_candles = None
    if args.htf_data_path:
        htf_candles = load_candles(
            Path(args.htf_data_path),
            symbol=args.symbol,
            timeframe=args.htf_timeframe,
        )
    engine = DeterministicBacktestEngine(
        execution_engine=ExecutionEngine(
            commission_rate=args.commission_rate,
            slippage_pct=args.slippage_pct,
        ),
        initial_balance=args.initial_balance,
        risk_per_trade_pct=args.risk_pct,
        require_htf_alignment=args.require_htf,
        swing_left=args.swing_left,
        swing_right=args.swing_right,
        liquidity_lookback=args.liquidity_lookback,
        po3_lookback=args.po3_lookback,
        min_rr=args.min_rr,
        min_stop_ticks=args.min_stop_ticks,
        max_stop_cost_r=args.max_stop_cost_r,
        min_net_reward_r=args.min_net_reward_r,
        price_step=args.price_step,
    )
    result = engine.run_backtest(candles, htf_candles)
    print_result(result)
    # The engine counters are stage-level diagnostics, not a trading signal.
    diagnostics = engine.last_diagnostics
    print(
        "Signal Diagnostics\n"
        f"Raw PO3 Signals : {diagnostics['raw_po3_signals']}\n"
        f"HTF Filtered    : {diagnostics['htf_filtered']}\n"
        f"R:R Filtered    : {diagnostics['rr_filtered']}\n"
        f"Stop Guard      : {diagnostics['stop_filtered']}\n"
        f"Cost Guard      : {diagnostics['cost_filtered']}\n"
        f"Entry-bar Stops : {diagnostics['entry_bar_stop_ambiguities']}\n"
        f"Swing Highs     : {diagnostics['swing_highs']}\n"
        f"Swing Lows      : {diagnostics['swing_lows']}\n"
        f"Liquidity Sweeps: {diagnostics['liquidity_sweeps']}\n"
        f"MSS Events      : {diagnostics['mss_events']}"
    )
    reports = engine.last_exit_policy_reports
    if reports:
        print("\nCounterfactual Exit Policies (same filled signals, fees included)")
        for name in ("BASELINE", "VARIANT_A", "VARIANT_B"):
            report = reports[name]
            print(
                f"{name:10} trades={len(report.trades):3d} "
                f"gross_exp={report.gross_expectancy_r:8.4f}R "
                f"net_exp={report.expectancy_r:8.4f}R "
                f"fees={report.fee_drag_r:9.4f}R "
                f"net={report.net_r:9.4f}R "
                f"max_dd={report.max_drawdown_r:8.4f}R "
                f"win_rate={report.win_rate:7.2%} "
                f"pf={report.profit_factor:8.3f}"
            )
    if args.output_json:
        Path(args.output_json).write_text(
            result_to_json(result), encoding="utf-8"
        )
    return result


def load_candles(
    path: Path,
    *,
    symbol: str,
    timeframe: Optional[str],
) -> list[Candlestick]:
    if not path.is_file():
        raise FileNotFoundError(f"data file does not exist: {path}")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", newline="", encoding="utf-8-sig") as handle:
            records = list(csv.DictReader(handle))
    elif suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            payload = payload.get("candles", payload.get("data"))
        if not isinstance(payload, list):
            raise ValueError("JSON candle data must be a list or {candles: [...]}")
        records = payload
    else:
        raise ValueError("data path must have .csv or .json extension")
    if not records:
        raise ValueError("candle data is empty")
    return [
        _record_to_candle(record, symbol=symbol, timeframe=timeframe)
        for record in records
    ]


def _record_to_candle(
    record: Any,
    *,
    symbol: str,
    timeframe: Optional[str],
) -> Candlestick:
    if not isinstance(record, dict):
        raise ValueError("each candle record must be an object")
    record_symbol = str(record.get("symbol") or symbol)
    record_timeframe = str(record.get("timeframe") or timeframe or "")
    if not record_timeframe:
        raise ValueError("timeframe is required in data or CLI arguments")
    if record_symbol != symbol:
        raise ValueError(
            f"data symbol {record_symbol!r} does not match requested {symbol!r}"
        )
    if timeframe is not None and record_timeframe != timeframe:
        raise ValueError(
            f"data timeframe {record_timeframe!r} does not match requested {timeframe!r}"
        )
    event_value = _first(record, "event_time", "timestamp", "time")
    available_value = _first(record, "available_at")
    if available_value is None:
        raise ValueError("available_at is required to prevent future leakage")
    return Candlestick(
        symbol=record_symbol,
        timeframe=record_timeframe,
        event_time=_parse_datetime(event_value, "event_time"),
        available_at=_parse_datetime(available_value, "available_at"),
        open=float(_first(record, "open")),
        high=float(_first(record, "high")),
        low=float(_first(record, "low")),
        close=float(_first(record, "close")),
        volume=float(_first(record, "volume", "vol")),
    )


def _first(record: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in record and record[key] not in (None, ""):
            return record[key]
    raise ValueError(f"missing required candle field: {keys[0]}")


def _parse_datetime(value: Any, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} must be an ISO-8601 string")
    normalized = value.replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"invalid {field_name}: {value!r}") from exc


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    run_from_args(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
