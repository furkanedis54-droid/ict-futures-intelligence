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
        self.candles: List[Candlestick] = []
        self.swing_detector = SwingDetector()
        self.break_detector = StructureBreakDetector()
        self.sweep_detector = LiquiditySweepDetector()
        self.fvg_detector = FVGDetector()
        self.ob_detector = OrderBlockDetector()
        self.strategy = PO3StrategyEngine()
        self._notified: set[tuple] = set()

    async def run(self) -> None:
        async for candle in self.streamer.stream():
            if self.candles and candle.event_time <= self.candles[-1].event_time:
                continue
            self.candles.append(candle)
            swings = self.swing_detector.detect_swings(self.candles)
            breaks = self.break_detector.detect_breaks(self.candles, swings)
            sweeps = self.sweep_detector.detect_sweeps(self.candles, [], swings)
            fvgs = self.fvg_detector.detect_fvgs(self.candles, as_of=candle.available_at)
            obs = self.ob_detector.detect_order_blocks(self.candles, breaks, as_of=candle.available_at)
            signals = self.strategy.generate_signals(self.candles, sweeps, breaks, fvgs, obs, as_of=candle.available_at)
            for signal in signals:
                key = (signal.symbol, signal.timeframe, signal.side, signal.entry_price, signal.created_at)
                if key in self._notified:
                    continue
                self._notified.add(key)
                self.notifier.send_signal(signal)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the closed-bar Binance live runner")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--interval", default="1h", choices=["15m", "1h", "4h", "1d"])
    args = parser.parse_args()
    runner = LiveRunner(BinanceKlineStreamer(args.symbol, args.interval), TelegramNotifier())
    asyncio.run(runner.run())


if __name__ == "__main__":
    main()
