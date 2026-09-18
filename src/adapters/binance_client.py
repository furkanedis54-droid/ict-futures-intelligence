"""Small Binance USD-M Futures REST adapter.

Only public market-data endpoints live here.  Keeping REST conversion in one
place ensures the warm-up path and the WebSocket path produce the same domain
contract without involving strategy code.
"""
from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core.domain import Candlestick


_INTERVALS = {"15m", "1h", "4h", "1d"}


def _read_json(url: str, *, timeout: float) -> object:
    request = Request(url, headers={"User-Agent": "ict-futures-intelligence/1.0"})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_active_usdt_symbols(*, timeout: float = 10.0) -> list[str]:
    info = _read_json(
        "https://fapi.binance.com/fapi/v1/exchangeInfo", timeout=timeout
    )
    return [
        item["symbol"]
        for item in info.get("symbols", [])
        if item.get("status") == "TRADING" and item.get("quoteAsset") == "USDT"
    ]


def fetch_price_steps(
    symbols: list[str] | tuple[str, ...] | None = None,
    *,
    timeout: float = 10.0,
) -> dict[str, Decimal]:
    """Return Binance PRICE_FILTER tick sizes for active USD-M symbols."""
    requested = {item.strip().upper() for item in symbols or () if item.strip()}
    info = _read_json(
        "https://fapi.binance.com/fapi/v1/exchangeInfo", timeout=timeout
    )
    steps: dict[str, Decimal] = {}
    for item in info.get("symbols", []):
        symbol = str(item.get("symbol") or "").upper()
        if not symbol or (requested and symbol not in requested):
            continue
        price_filter = next(
            (
                value
                for value in item.get("filters", [])
                if value.get("filterType") == "PRICE_FILTER"
            ),
            None,
        )
        try:
            step = Decimal(str(price_filter["tickSize"]))
        except (InvalidOperation, KeyError, TypeError):
            continue
        if step > 0:
            steps[symbol] = step
    return steps


def fetch_historical_candles(
    symbol: str,
    interval: str = "15m",
    *,
    limit: int = 100,
    timeout: float = 10.0,
    now: datetime | None = None,
) -> list[Candlestick]:
    """Return only fully closed USD-M Futures klines in chronological order."""
    if interval not in _INTERVALS:
        raise ValueError("unsupported interval")
    if not 1 <= limit <= 1500:
        raise ValueError("limit must be between 1 and 1500")
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("symbol must not be empty")

    # Binance normally includes the currently forming bar, so request one
    # extra row and remove it through the close-time cutoff below.
    query = urlencode(
        {"symbol": symbol, "interval": interval, "limit": min(limit + 1, 1500)}
    )
    rows = _read_json(
        f"https://fapi.binance.com/fapi/v1/klines?{query}", timeout=timeout
    )
    cutoff = now or datetime.now(timezone.utc)
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    cutoff = cutoff.astimezone(timezone.utc)

    candles: list[Candlestick] = []
    for row in rows:
        event_time = datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc)
        # Binance reports kline closeTime as the final millisecond inside the
        # interval.  The candle becomes usable on the following boundary.
        available_at = (
            datetime.fromtimestamp(int(row[6]) / 1000, tz=timezone.utc)
            + timedelta(milliseconds=1)
        )
        if available_at > cutoff:
            continue
        candles.append(
            Candlestick(
                symbol=symbol,
                timeframe=interval,
                event_time=event_time,
                available_at=available_at,
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
            )
        )
    return sorted(candles, key=lambda candle: candle.event_time)[-limit:]
