"""Binance closed-kline WebSocket adapter.

The adapter emits only closed candles.  The optional ``websockets`` package is
imported lazily so the core and backtest remain dependency free.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timezone
from typing import AsyncIterator, Optional

from core.domain import Candlestick


class BinanceKlineStreamer:
    def __init__(
        self,
        symbol: str = "BTCUSDT",
        interval: str = "1h",
        *,
        futures: bool = True,
        max_backoff: float = 60.0,
    ) -> None:
        if interval not in {"15m", "1h", "4h", "1d"}:
            raise ValueError("unsupported interval")
        self.symbol = symbol.lower()
        self.interval = interval
        self.endpoint = (
            "wss://fstream.binance.com/ws/"
            if futures else "wss://stream.binance.com:9443/ws/"
        ) + f"{self.symbol}@kline_{interval}"
        self.max_backoff = max_backoff

    @staticmethod
    def parse_message(payload: str | bytes | dict) -> Optional[Candlestick]:
        data = json.loads(payload) if isinstance(payload, (str, bytes)) else payload
        kline = data.get("k", data)
        if not kline.get("x", False):
            return None
        symbol = str(kline.get("s") or data.get("s") or "").upper()
        interval = str(kline.get("i") or "")
        event_ms = int(kline["t"])
        close_ms = int(kline.get("T", event_ms))
        event_time = datetime.fromtimestamp(event_ms / 1000, tz=timezone.utc)
        available_at = datetime.fromtimestamp(close_ms / 1000, tz=timezone.utc)
        return Candlestick(
            symbol=symbol,
            timeframe=interval,
            event_time=event_time,
            available_at=available_at,
            open=float(kline["o"]), high=float(kline["h"]),
            low=float(kline["l"]), close=float(kline["c"]),
            volume=float(kline["v"]),
        )

    async def stream(self) -> AsyncIterator[Candlestick]:
        try:
            import websockets
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError("Install 'websockets' to use live streaming") from exc
        backoff = 1.0
        while True:
            try:
                async with websockets.connect(
                    self.endpoint, ping_interval=20, ping_timeout=20
                ) as connection:
                    backoff = 1.0
                    async for message in connection:
                        candle = self.parse_message(message)
                        if candle is not None:
                            yield candle
            except asyncio.CancelledError:
                raise
            except Exception:
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, self.max_backoff)


# Descriptive aliases keep the adapter easy to discover for callers.
BinanceWebSocketStreamer = BinanceKlineStreamer
BinanceLiveStreamer = BinanceKlineStreamer
