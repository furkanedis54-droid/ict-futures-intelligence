"""End-to-end causal pipeline and prefix-invariance regression tests."""

import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cli.main import load_candles
from core.domain import BacktestResult, Candlestick
from engine.backtest import DeterministicBacktestEngine
from engine.imbalance import BreakerBlockDetector, FVGDetector, OrderBlockDetector
from engine.liquidity import LiquidityPoolDetector, LiquiditySweepDetector
from engine.strategy import MultiTimeframeConfluenceEngine, PO3StrategyEngine
from engine.structure import StructureBreakDetector, SwingDetector


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


def _write_csv(path: Path, candles: list[Candlestick]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "symbol", "timeframe", "event_time", "available_at",
                "open", "high", "low", "close", "volume",
            ],
        )
        writer.writeheader()
        for candle in candles:
            writer.writerow({
                "symbol": candle.symbol,
                "timeframe": candle.timeframe,
                "event_time": candle.event_time.isoformat(),
                "available_at": candle.available_at.isoformat(),
                "open": candle.open,
                "high": candle.high,
                "low": candle.low,
                "close": candle.close,
                "volume": candle.volume,
            })


def _candles(count: int = 18) -> list[Candlestick]:
    closes = [
        101, 104, 100, 105, 101, 106, 98, 100, 102,
        99, 107, 103, 109, 104, 110, 105, 111, 106,
    ][:count]
    result = []
    for index, close in enumerate(closes):
        event_time = START + timedelta(hours=index)
        open_price = close - 1 if index % 2 else close + 1
        high = max(open_price, close) + 1
        low = min(open_price, close) - 1
        result.append(Candlestick(
            symbol="BTCUSDT",
            timeframe="1h",
            event_time=event_time,
            available_at=event_time + timedelta(hours=1),
            open=open_price,
            high=high,
            low=low,
            close=close,
            volume=100.0 + index,
        ))
    return result


def _pipeline(candles: list[Candlestick], as_of: datetime) -> BacktestResult:
    prefix = [candle for candle in candles if candle.available_at <= as_of]
    swings = SwingDetector().detect_swings(prefix)
    breaks = StructureBreakDetector().detect_breaks(prefix, swings)
    pools = LiquidityPoolDetector().detect_pools(swings, as_of=as_of)
    sweeps = LiquiditySweepDetector().detect_sweeps(prefix, pools, swings)
    fvgs = FVGDetector().detect_fvgs(prefix, as_of=as_of)
    obs = OrderBlockDetector().detect_order_blocks(prefix, breaks, as_of=as_of)
    BreakerBlockDetector().detect_breaker_blocks(obs, breaks, prefix, as_of=as_of)
    strategy_signals = PO3StrategyEngine().generate_signals(
        prefix, sweeps, breaks, fvgs, obs, as_of=as_of
    )
    MultiTimeframeConfluenceEngine().filter_and_score_signals(
        strategy_signals, prefix, swings, fvgs, obs,
        require_htf_alignment=False, as_of=as_of,
    )
    return DeterministicBacktestEngine(
        sweeps=sweeps, breaks=breaks, fvgs=fvgs, obs=obs,
    ).run_backtest(prefix)


def test_full_pipeline_loads_and_runs_all_causal_layers(tmp_path: Path) -> None:
    source = _candles()
    path = tmp_path / "BTCUSDT-1h.csv"
    _write_csv(path, source)
    loaded = load_candles(path, symbol="BTCUSDT", timeframe="1h")
    result = _pipeline(loaded, loaded[-1].available_at)

    assert len(loaded) == len(source)
    assert isinstance(result, BacktestResult)
    assert len(result.equity_curve) == len(source)
    assert result.metrics.total_trades == len(result.executed_trades)


def test_midpoint_analysis_is_invariant_to_future_price_append(tmp_path: Path) -> None:
    source = _candles()
    path = tmp_path / "BTCUSDT-1h.csv"
    _write_csv(path, source)
    loaded = load_candles(path, symbol="BTCUSDT", timeframe="1h")
    midpoint = loaded[9].available_at

    truncated = _pipeline(loaded[:10], midpoint)
    full_with_as_of = _pipeline(loaded, midpoint)

    assert truncated == full_with_as_of
    assert all(
        signal.created_at <= midpoint
        for signal in full_with_as_of.generated_signals
    )
