"""Binance closed-kline WebSocket adapter.

The adapter emits only closed candles.  The optional ``websockets`` package is
imported lazily so the core and backtest remain dependency free.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
from urllib.parse import urlencode
from urllib.request import urlopen
from datetime import datetime, timedelta, timezone
from typing import AsyncIterator, Optional

_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from core.domain import Candlestick
from adapters.binance_client import fetch_active_usdt_symbols

logger = logging.getLogger(__name__)


class BinanceKlineStreamer:
    def __init__(
        self,
        symbol: str = "BTCUSDT",
        interval: str = "1h",
        *,
        symbols: Optional[list[str]] = None,
        futures: bool = True,
        max_backoff: float = 60.0,
    ) -> None:
        if interval not in {"15m", "1h", "4h", "1d"}:
            raise ValueError("unsupported interval")
        selected = symbols or [symbol]
        selected = [str(item).strip().upper() for item in selected if str(item).strip()]
        if not selected:
            raise ValueError("at least one symbol is required")
        self.symbols = tuple(dict.fromkeys(selected))
        self.symbol = self.symbols[0].lower()
        self.interval = interval
        # Binance migrated USD-M regular market streams (including klines) to
        # the routed /market endpoint.  The legacy unrouted endpoint still
        # handshakes but no longer pushes klines after 2026-04-23.
        base = (
            "wss://fstream.binance.com/market/"
            if futures
            else "wss://stream.binance.com:9443/"
        )
        streams = "/".join(f"{item.lower()}@kline_{interval}" for item in self.symbols)
        self.endpoint = base + (f"stream?streams={streams}" if len(self.symbols) > 1 else f"ws/{streams}")
        self.max_backoff = max_backoff
        self.connected = False
        self.last_error: Optional[str] = None
        self.reconnect_count = 0
        self.raw_message_count = 0
        self.last_message_at: Optional[datetime] = None

    @staticmethod
    def top_volume_symbols(limit: int = 50, *, timeout: float = 10.0) -> list[str]:
        """Return liquid, currently trading USDT perpetual symbols by 24h quote volume."""
        if not isinstance(limit, int) or limit < 0:
            raise ValueError("limit must be a non-negative integer")
        allowed = set(fetch_active_usdt_symbols(timeout=timeout))
        with urlopen("https://fapi.binance.com/fapi/v1/ticker/24hr", timeout=timeout) as response:
            tickers = json.loads(response.read().decode("utf-8"))
        ranked = sorted(
            (item for item in tickers if item.get("symbol") in allowed),
            key=lambda item: float(item.get("quoteVolume", 0.0)), reverse=True,
        )
        return [item["symbol"] for item in (ranked if limit == 0 else ranked[:limit])]

    @staticmethod
    def parse_message(payload: str | bytes | dict) -> Optional[Candlestick]:
        data = json.loads(payload) if isinstance(payload, (str, bytes)) else payload
        if "data" in data and isinstance(data["data"], dict):
            data = data["data"]
        kline = data.get("k", data)
        if not kline.get("x", False):
            return None
        symbol = str(kline.get("s") or data.get("s") or "").upper()
        interval = str(kline.get("i") or "")
        event_ms = int(kline["t"])
        close_ms = int(kline.get("T", event_ms))
        event_time = datetime.fromtimestamp(event_ms / 1000, tz=timezone.utc)
        available_at = (
            datetime.fromtimestamp(close_ms / 1000, tz=timezone.utc)
            + timedelta(milliseconds=1)
        )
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
                    self.endpoint,
                    ping_interval=150,
                    ping_timeout=600,
                    open_timeout=20,
                    close_timeout=10,
                ) as connection:
                    backoff = 1.0
                    self.connected = True
                    logger.info(
                        "WebSocket connected to Binance kline stream; listening to %d symbol(s)",
                        len(self.symbols),
                    )
                    while True:
                        message = await asyncio.wait_for(connection.recv(), timeout=30.0)
                        self.raw_message_count += 1
                        self.last_message_at = datetime.now(timezone.utc)
                        self.last_error = None
                        candle = self.parse_message(message)
                        if candle is not None:
                            yield candle
            except asyncio.CancelledError:
                self.connected = False
                logger.info("WebSocket stream cancelled")
                raise
            except Exception as exc:
                self.connected = False
                self.last_error = f"{type(exc).__name__}: {exc}"
                self.reconnect_count += 1
                logger.warning("WebSocket disconnected; reconnecting in %.1fs", backoff)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, self.max_backoff)


# Descriptive aliases keep the adapter easy to discover for callers.
BinanceWebSocketStreamer = BinanceKlineStreamer
BinanceLiveStreamer = BinanceKlineStreamer
