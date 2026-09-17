import json
from pathlib import Path

from cli.main import create_parser, main, parse_args, run_from_args


def csv_text() -> str:
    return """symbol,timeframe,event_time,available_at,open,high,low,close,volume
BTCUSDT,1h,2026-09-17T00:00:00+00:00,2026-09-17T01:00:00+00:00,100,102,98,101,10
BTCUSDT,1h,2026-09-17T01:00:00+00:00,2026-09-17T02:00:00+00:00,101,103,99,102,11
BTCUSDT,1h,2026-09-17T02:00:00+00:00,2026-09-17T03:00:00+00:00,102,104,100,103,12
"""


def test_cli_argument_defaults_and_overrides() -> None:
    defaults = parse_args(["--data-path", "candles.csv"])
    assert defaults.symbol == "BTCUSDT"
    assert defaults.timeframe == "1h"
    assert defaults.htf_timeframe == "4h"
    assert defaults.require_htf is True
    assert defaults.initial_balance == 10000.0
    assert defaults.risk_pct == 0.01

    custom = parse_args(
        [
            "--data-path",
            "candles.json",
            "--htf-data-path",
            "htf.csv",
            "--symbol",
            "ETHUSDT",
            "--timeframe",
            "15m",
            "--htf-timeframe",
            "1h",
            "--initial-balance",
            "2500",
            "--risk-pct",
            "0.02",
            "--output-json",
            "result.json",
        ]
    )
    assert custom.htf_data_path == "htf.csv"
    assert custom.symbol == "ETHUSDT"
    assert custom.timeframe == "15m"
    assert custom.htf_timeframe == "1h"
    assert custom.require_htf is True
    assert custom.initial_balance == 2500.0
    assert custom.risk_pct == 0.02
    assert custom.output_json == "result.json"

    disabled = parse_args(["--data-path", "candles.csv", "--no-htf-require"])
    assert disabled.require_htf is False


def test_cli_csv_runs_end_to_end_and_writes_json(
    tmp_path: Path, capsys
) -> None:
    data_path = tmp_path / "candles.csv"
    output_path = tmp_path / "report.json"
    data_path.write_text(csv_text(), encoding="utf-8")

    args = parse_args(
        [
            "--data-path",
            str(data_path),
            "--output-json",
            str(output_path),
        ]
    )
    result = run_from_args(args)
    report = json.loads(output_path.read_text(encoding="utf-8"))

    assert result.metrics.total_trades == 0
    assert len(result.equity_curve) == 3
    assert report["metrics"]["total_trades"] == 0
    assert report["generated_signals"] == 0
    assert "Backtest Performance" in capsys.readouterr().out


def test_cli_main_returns_success_for_csv(tmp_path: Path, capsys) -> None:
    data_path = tmp_path / "candles.csv"
    data_path.write_text(csv_text(), encoding="utf-8")

    assert main(["--data-path", str(data_path)]) == 0
    assert "Equity Curve" in capsys.readouterr().out
