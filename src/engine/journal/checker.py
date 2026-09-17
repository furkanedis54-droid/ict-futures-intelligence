"""Point-in-time signal outcome checker."""
from __future__ import annotations
import asyncio
from typing import Any, AsyncIterable


class OutcomeChecker:
    def __init__(self, journal: Any) -> None:
        self.journal = journal

    def process_candle(self, candle: Any) -> int:
        """Resolve pending signals using this closed candle only (SL wins ties)."""
        resolved = 0
        for row in self.journal.pending_signals():
            if row["symbol"] != candle.symbol or candle.available_at.isoformat() <= row["timestamp"]:
                continue
            hit_sl = candle.low <= row["stop_loss"] if row["direction"] == "BUY" else candle.high >= row["stop_loss"]
            hit_tp = candle.high >= row["tp1"] if row["direction"] == "BUY" else candle.low <= row["tp1"]
            if hit_sl or hit_tp:
                self.journal.update_status(row["id"], "LOSS" if hit_sl else "WIN")
                resolved += 1
        return resolved

    async def run(self, candles: AsyncIterable[Any], interval: float = 1.0) -> None:
        async for candle in candles:
            self.process_candle(candle)
            if interval:
                await asyncio.sleep(interval)
