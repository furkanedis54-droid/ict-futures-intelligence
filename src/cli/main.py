"""Command-line entry point for deterministic candle backtests."""

import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
from typing import Any, Optional

from core.domain import Candlestick, BacktestResult
from engine.backtest import DeterministicBacktestEngine

from .formatter import print_result, result_to_json


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ict-backtest",
        description="Run a deterministic ICT futures candle backtest.",
    )
    parser.add_argument("--data-path", required=True, help="CSV or JSON OHLCV path")
    parser.add_argument("--htf-data-path", help="Optional HTF CSV or JSON path")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--timeframe", default="1h")
    parser.add_argument("--initial-balance", type=float, default=10000.0)
    parser.add_argument("--risk-pct", type=float, default=0.01)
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
            timeframe=None,
        )
    result = DeterministicBacktestEngine(
        initial_balance=args.initial_balance,
        risk_per_trade_pct=args.risk_pct,
    ).run_backtest(candles, htf_candles)
    print_result(result)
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
    record_symbol = str(record.get("symbol", symbol))
    record_timeframe = str(record.get("timeframe", timeframe or ""))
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
