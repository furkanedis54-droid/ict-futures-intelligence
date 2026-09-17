"""Minimal live closed-bar runner wiring adapters to the deterministic engines."""

from __future__ import annotations

import argparse
import asyncio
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
from engine.structure import StructureBreakDetector, SwingDetector
from core.domain import Candlestick


class LiveRunner:
    def __init__(self, streamer: BinanceKlineStreamer, notifier: TelegramNotifier, *, require_htf_alignment: bool = False) -> None:
        self.streamer = streamer
        self.notifier = notifier
        self.require_htf_alignment = require_htf_alignment
        self.candles_by_symbol: dict[str, List[Candlestick]] = {}
        self.swing_detector = SwingDetector()
        self.break_detector = StructureBreakDetector()
        self.sweep_detector = LiquiditySweepDetector()
        self.fvg_detector = FVGDetector()
        self.ob_detector = OrderBlockDetector()
        self.strategy_by_symbol: dict[str, PO3StrategyEngine] = {}
        self._notified: set[tuple] = set()

    async def run(self) -> None:
        async for candle in self.streamer.stream():
            candles = self.candles_by_symbol.setdefault(candle.symbol, [])
            if candles and candle.event_time <= candles[-1].event_time:
                continue
            candles.append(candle)
            swings = self.swing_detector.detect_swings(candles)
            breaks = self.break_detector.detect_breaks(candles, swings)
            sweeps = self.sweep_detector.detect_sweeps(candles, [], swings)
            fvgs = self.fvg_detector.detect_fvgs(candles, as_of=candle.available_at)
            obs = self.ob_detector.detect_order_blocks(candles, breaks, as_of=candle.available_at)
            strategy = self.strategy_by_symbol.setdefault(candle.symbol, PO3StrategyEngine())
            signals = strategy.generate_signals(candles, sweeps, breaks, fvgs, obs, as_of=candle.available_at)
            for signal in signals:
                key = (signal.symbol, signal.timeframe, signal.side, signal.entry_price, signal.created_at)
                if key in self._notified:
                    continue
                self._notified.add(key)
                self.notifier.send_signal(signal)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the closed-bar Binance live runner")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--symbols", nargs="+", help="Symbols, comma-separated or space-separated (overrides --symbol)")
    parser.add_argument("--top-volume", type=int, metavar="N", help="Discover top N USDT perpetuals by 24h volume")
    parser.add_argument("--interval", default="1h", choices=["15m", "1h", "4h", "1d"])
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
    runner = LiveRunner(BinanceKlineStreamer(symbols[0], args.interval, symbols=symbols), TelegramNotifier())
    asyncio.run(runner.run())


if __name__ == "__main__":
    main()
