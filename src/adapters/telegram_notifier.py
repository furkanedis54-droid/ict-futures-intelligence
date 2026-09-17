"""Telegram Bot API notification adapter."""

from __future__ import annotations

import html
import json
import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core.domain import SignalSide, TradeSignal


class TelegramNotifier:
    def __init__(self, token: str | None = None, chat_id: str | None = None) -> None:
        self.token = token or os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID", "-1004305547559")

    @property
    def configured(self) -> bool:
        return bool(self.token and self.chat_id)

    def format_signal(self, signal: TradeSignal) -> str:
        side = html.escape(signal.side.value)
        tp2 = getattr(signal, "take_profit_2", signal.take_profit)
        return (
            f"<b>{html.escape(signal.symbol)} {side}</b>\n"
            f"Entry: <code>{signal.entry_price:.8f}</code>\n"
            f"Stop Loss: <code>{signal.stop_loss:.8f}</code>\n"
            f"TP1: <code>{signal.take_profit:.8f}</code>\n"
            f"TP2: <code>{float(tp2):.8f}</code>\n"
            f"R:R: <code>{signal.risk_reward_ratio:.2f}</code>\n"
            f"Time: <code>{signal.created_at.isoformat()}</code>"
        )

    def send_signal(self, signal: TradeSignal) -> bool:
        if not self.configured:
            return False
        body = urlencode({"chat_id": self.chat_id, "text": self.format_signal(signal), "parse_mode": "HTML"}).encode()
        request = Request(
            f"https://api.telegram.org/bot{self.token}/sendMessage",
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            result = json.loads(response.read().decode("utf-8"))
        return bool(result.get("ok"))


TelegramNotifierAdapter = TelegramNotifier
