"""Binance Futures symbol discovery adapter."""
from __future__ import annotations
import json
from urllib.request import urlopen


def fetch_active_usdt_symbols(*, timeout: float = 10.0) -> list[str]:
    with urlopen("https://fapi.binance.com/fapi/v1/exchangeInfo", timeout=timeout) as response:
        info = json.loads(response.read().decode("utf-8"))
    return [item["symbol"] for item in info.get("symbols", []) if item.get("status") == "TRADING" and item.get("quoteAsset") == "USDT"]
