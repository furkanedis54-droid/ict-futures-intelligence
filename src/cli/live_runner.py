"""Minimal live closed-bar runner wiring adapters to the deterministic engines."""

from __future__ import annotations

import argparse
import asyncio
import logging
from datetime import datetime, timezone
import os
import sys
from typing import List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from adapters.live_streamer import BinanceKlineStreamer
from adapters.telegram_notifier import TelegramNotifier
from engine.imbalance import FVGDetector, OrderBlockDetector
from engine.liquidity import LiquiditySweepDetector
from engine.strategy import PO3StrategyEngine
from engine.strategy import MultiTimeframeConfluenceEngine
from engine.structure import StructureBreakDetector, SwingDetector
from core.domain import Candlestick
from adapters.database import SQLiteTradeJournal
from engine.journal import OutcomeChecker

logger = logging.getLogger(__name__)


class LiveRunner:
    def __init__(
        self,
        streamer: BinanceKlineStreamer,
        notifier: TelegramNotifier,
        *,
        require_htf_alignment: bool = False,
        min_rr: float = 0.5,
        risk_pct: float = 0.005,
        htf_interval: str = "1h",
        journal=None,
    ) -> None:
        if min_rr <= 0:
            raise ValueError("min_rr must be positive")
        if not 0.0 < risk_pct <= 1.0:
            raise ValueError("risk_pct must be in (0, 1]")
        if htf_interval not in {"1h", "4h", "1d"}:
            raise ValueError("unsupported htf_interval")
        self.streamer = streamer
        self.notifier = notifier
        self.require_htf_alignment = require_htf_alignment
        self.min_rr = min_rr
        self.risk_pct = risk_pct
        self.htf_interval = htf_interval
        self.journal = journal
        self.outcome_checker = OutcomeChecker(journal) if journal is not None else None
        self.candles_by_symbol: dict[str, List[Candlestick]] = {}
        self.swing_detector = SwingDetector()
        self.break_detector = StructureBreakDetector()
        self.sweep_detector = LiquiditySweepDetector()
        self.fvg_detector = FVGDetector()
        self.ob_detector = OrderBlockDetector()
        self.strategy_by_symbol: dict[str, PO3StrategyEngine] = {}
        self.confluence = MultiTimeframeConfluenceEngine(self.htf_interval)
        self.confluence_engine = self.confluence
        self._notified: set[tuple] = set()
        self.signal_history = []
        self.scan_logs: list[dict] = []
        self.active_positions_by_symbol: dict[str, int] = {}
        self.metrics: dict = {}
        self.diagnostics: dict = {
            "closed_candles": 0,
            "symbols_with_data": 0,
            "swings": 0,
            "sweeps": 0,
            "mss": 0,
            "fvgs": 0,
            "signals": 0,
        }
        self.recent_sweeps: list[dict] = []
        self.last_scan_at = None
        self.running = False

    @property
    def symbols(self) -> tuple[str, ...]:
        return tuple(self.streamer.symbols)

    async def run(self) -> None:
        self.running = True
        async for candle in self.streamer.stream():
            candles = self.candles_by_symbol.setdefault(candle.symbol, [])
            if candles and candle.event_time <= candles[-1].event_time:
                continue
            candles.append(candle)
            self.last_scan_at = candle.available_at
            if self.outcome_checker:
                self.outcome_checker.process_candle(candle)
            logger.info(
                "Candle closed. Scanning %d symbols...",
                len(self.streamer.symbols),
            )
            self.scan_logs.append({"symbol": candle.symbol, "available_at": candle.available_at.isoformat(), "message": "Candle closed"})
            swings = self.swing_detector.detect_swings(candles)
            breaks = self.break_detector.detect_breaks(candles, swings)
            sweeps = self.sweep_detector.detect_sweeps(candles, [], swings)
            fvgs = self.fvg_detector.detect_fvgs(candles, as_of=candle.available_at)
            obs = self.ob_detector.detect_order_blocks(candles, breaks, as_of=candle.available_at)
            mss_count = sum(event.break_type.value == "MSS" for event in breaks)
            self.diagnostics = {
                "closed_candles": sum(len(items) for items in self.candles_by_symbol.values()),
                "symbols_with_data": len(self.candles_by_symbol),
                "swings": len(swings),
                "sweeps": len(sweeps),
                "mss": mss_count,
                "fvgs": len(fvgs),
                "signals": len(self.signal_history),
            }
            if sweeps:
                latest_sweep = sweeps[-1]
                self.recent_sweeps.append({
                    "symbol": candle.symbol,
                    "type": latest_sweep.sweep_type.value,
                    "level": latest_sweep.swept_level_price,
                    "confirmed_at": latest_sweep.confirmed_at.isoformat(),
                })
            strategy = self.strategy_by_symbol.setdefault(
                candle.symbol, PO3StrategyEngine(min_rr=self.min_rr)
            )
            signals = strategy.generate_signals(candles, sweeps, breaks, fvgs, obs, as_of=candle.available_at)
            logger.info(
                "Scan complete: %d symbol(s) processed, %d eliminated, %d signal(s) found",
                len(self.candles_by_symbol),
                max(0, len(self.streamer.symbols) - len(self.candles_by_symbol)),
                len(signals),
            )
            self.scan_logs.append({"symbol": candle.symbol, "available_at": candle.available_at.isoformat(), "message": f"Scan complete; swings={len(swings)} sweeps={len(sweeps)} mss={mss_count} fvgs={len(fvgs)} signals={len(signals)}"})
            for signal in signals:
                key = (signal.symbol, signal.timeframe, signal.side, signal.entry_price, signal.created_at)
                if key in self._notified:
                    continue
                self._notified.add(key)
                self.signal_history.append(signal)
                if self.journal:
                    self.journal.save_signal(signal)
                logger.info(
                    "[SIGNAL FOUND] %s %s entry=%.8f rr=%.2f",
                    signal.symbol,
                    signal.side.value,
                    signal.entry_price,
                    signal.risk_reward_ratio,
                )
                self.notifier.send_signal(signal)
            if self.journal:
                self.metrics = self.journal.metrics()
        self.running = False


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Run the closed-bar Binance live runner")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--symbols", nargs="+", help="Symbols, comma-separated or space-separated (overrides --symbol)")
    parser.add_argument("--top-volume", type=int, metavar="N", help="Discover top N USDT perpetuals by 24h volume")
    parser.add_argument("--interval", default="1h", choices=["15m", "1h", "4h", "1d"])
    parser.add_argument("--min-rr", type=float, default=0.5)
    parser.add_argument("--risk-pct", type=float, default=0.005)
    parser.add_argument("--htf-interval", choices=["1h", "4h", "1d"], default="1h")
    args = parser.parse_args()
    if args.top_volume is not None:
        if args.top_volume <= 0:
            parser.error("--top-volume must be positive")
        symbols = BinanceKlineStreamer.top_volume_symbols(args.top_volume)
    elif args.symbols:
        symbols = [
            symbol.strip().upper()
            for value in args.symbols
            for symbol in value.split(",")
            if symbol.strip()
        ]
    else:
        symbols = [args.symbol]
    journal = SQLiteTradeJournal()
    runner = LiveRunner(
        BinanceKlineStreamer(symbols[0], args.interval, symbols=symbols),
        TelegramNotifier(),
        min_rr=args.min_rr,
        risk_pct=args.risk_pct,
        htf_interval=args.htf_interval,
        journal=journal,
    )
    try:
        asyncio.run(runner.run())
    except KeyboardInterrupt:
        print("Shutting down live streamer cleanly...")
        logger.info("Live runner stopped")


if __name__ == "__main__":
    main()
