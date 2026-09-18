"""Telegram Bot API notification adapter."""

from __future__ import annotations

import html
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core.domain import SignalSide, TradeSignal


class TelegramNotifier:
    def __init__(self, token: str | None = None, chat_id: str | None = None) -> None:
        self._load_local_env()
        self.token = token or os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")
        self.last_error: str | None = None

    @staticmethod
    def _load_local_env() -> None:
        """Load an ignored local .env without overriding process settings."""
        env_path = Path(__file__).resolve().parents[2] / ".env"
        if not env_path.is_file():
            return
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            name = name.strip()
            value = value.strip().strip('"').strip("'")
            if name and name.replace("_", "").isalnum():
                os.environ.setdefault(name, value)

    @property
    def configured(self) -> bool:
        return bool(self.token and self.chat_id)

    def format_signal(self, signal: TradeSignal) -> str:
        side = html.escape(signal.side.value)
        side_icon = "🟢" if signal.side is SignalSide.BUY else "🔴"
        direction = "LONG" if signal.side is SignalSide.BUY else "SHORT"
        tp2 = getattr(signal, "take_profit_2", signal.take_profit)
        return (
            "👑 <b>ICT KINGS · ONAYLI SETUP</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"{side_icon} <b>{html.escape(signal.symbol)} · {direction}</b>\n"
            f"⏱ Zaman Dilimi: <code>{html.escape(signal.timeframe)}</code>\n\n"
            f"🎯 Giriş: <code>{signal.entry_price:.8f}</code>\n"
            f"🛡 Yapısal Stop: <code>{signal.stop_loss:.8f}</code>\n"
            f"💎 TP1: <code>{signal.take_profit:.8f}</code>\n"
            f"🚀 TP2: <code>{float(tp2):.8f}</code>\n"
            f"⚖️ Risk / Ödül: <code>{signal.risk_reward_ratio:.2f}R</code>\n\n"
            f"🧭 Yön: <code>{side}</code>\n"
            f"🕒 Teyit (UTC): <code>{signal.created_at.isoformat()}</code>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "<i>Kapalı mum teyidi · Pozisyon boyutunu kişisel risk limitine göre hesapla.</i>"
        )

    def send_signal(self, signal: TradeSignal) -> bool:
        if not self.configured:
            self.last_error = "Telegram credentials are not configured"
            return False
        body = urlencode({"chat_id": self.chat_id, "text": self.format_signal(signal), "parse_mode": "HTML"}).encode()
        request = Request(
            f"https://api.telegram.org/bot{self.token}/sendMessage",
            data=body,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=10) as response:
                result = json.loads(response.read().decode("utf-8"))
            if not result.get("ok"):
                self.last_error = str(result.get("description") or "Telegram rejected request")
                return False
            self.last_error = None
            return True
        except HTTPError as exc:
            self.last_error = f"Telegram HTTP {exc.code}"
        except URLError as exc:
            self.last_error = f"Telegram network error: {exc.reason}"
        except (TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"Telegram delivery error: {type(exc).__name__}"
        return False


TelegramNotifierAdapter = TelegramNotifier
