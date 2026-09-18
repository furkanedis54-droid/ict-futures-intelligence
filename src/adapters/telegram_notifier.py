"""Telegram Bot API notification adapter."""

from __future__ import annotations

import html
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from adapters.symbol_display import display_symbol
from core.domain import SignalSide, TradeSignal


class TelegramNotifier:
    def __init__(
        self,
        token: str | None = None,
        chat_id: str | None = None,
        *,
        price_steps: dict[str, Decimal] | None = None,
    ) -> None:
        self._load_local_env()
        self.token = token or os.getenv("TELEGRAM_BOT_TOKEN")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID")
        self.price_steps = {
            str(symbol).upper(): Decimal(str(step))
            for symbol, step in (price_steps or {}).items()
        }
        self.last_error: str | None = None
        self.last_outcome = "NOT_ATTEMPTED"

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

    def _format_price(self, symbol: str, value: float) -> str:
        step = self.price_steps.get(symbol.upper())
        if step is None:
            absolute = abs(value)
            step = Decimal("0.01") if absolute >= 1 else Decimal("0.0001") if absolute >= 0.1 else Decimal("0.000001")
        try:
            quantized = (
                Decimal(str(value)) / step
            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step
        except InvalidOperation:
            return str(value)
        decimals = max(0, -step.normalize().as_tuple().exponent)
        return f"{quantized:.{decimals}f}"

    def format_signal(
        self,
        signal: TradeSignal,
        *,
        dispatched_at: datetime | None = None,
    ) -> str:
        side = html.escape(signal.side.value)
        side_icon = "🟢" if signal.side is SignalSide.BUY else "🔴"
        direction = "LONG" if signal.side is SignalSide.BUY else "SHORT"
        dispatched_at = dispatched_at or datetime.now(timezone.utc)
        if dispatched_at.tzinfo is None or dispatched_at.utcoffset() is None:
            raise ValueError("dispatched_at must be timezone-aware")
        # Turkey has used permanent UTC+03:00 since 2016.  A fixed offset keeps
        # local display deterministic on Windows hosts without an IANA tzdata package.
        local_zone = timezone(timedelta(hours=3), name="TRT")
        setup_time = signal.created_at.astimezone(local_zone).strftime("%d.%m.%Y %H:%M:%S TRT")
        dispatch_time = dispatched_at.astimezone(local_zone).strftime("%d.%m.%Y %H:%M:%S TRT")
        latency_ms = max(0, int((dispatched_at.astimezone(timezone.utc) - signal.created_at).total_seconds() * 1000))
        entry = self._format_price(signal.symbol, signal.entry_price)
        stop = self._format_price(signal.symbol, signal.stop_loss)
        tp1 = self._format_price(signal.symbol, signal.take_profit_1)
        tp2 = self._format_price(signal.symbol, signal.take_profit_2)
        close = self._format_price(signal.symbol, signal.trigger_candle.close)
        return (
            "👑 <b>ICT KINGS · ONAYLI SETUP</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            f"{side_icon} <b>{html.escape(display_symbol(signal.symbol))} · {direction} / {side}</b>\n"
            f"⏱ Periyot: <code>{html.escape(signal.timeframe)}</code>\n"
            "📌 Emir: <b>LIMIT · geri çekilme bekle</b>\n\n"
            f"🎯 Giriş: <code>{entry}</code>\n"
            f"🛡️ SL: <code>{stop}</code> <i>(yapısal geçersizlik)</i>\n"
            f"🥇 TP1: <code>{tp1}</code> <i>(1.50R)</i>\n"
            f"🥈 TP2: <code>{tp2}</code> <i>(yapısal hedef)</i>\n"
            f"⚖️ R:R (TP2): <code>{signal.risk_reward_ratio:.2f}R</code>\n"
            f"📍 Teyit kapanışı: <code>{close}</code>\n\n"
            f"🕒 Kurulum: <code>{setup_time}</code>\n"
            f"📨 Gönderim: <code>{dispatch_time}</code>\n"
            f"⚡ Algılama: <code>{latency_ms} ms</code>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "⚠️ <i>Market fiyatını kovalama; yalnızca planlanan giriş geri alınırsa değerlendir.</i>"
        )

    def send_signal(self, signal: TradeSignal) -> bool:
        if not self.configured:
            self.last_error = "Telegram credentials are not configured"
            self.last_outcome = "FAILED"
            return False
        dispatched_at = datetime.now(timezone.utc)
        body = urlencode({"chat_id": self.chat_id, "text": self.format_signal(signal, dispatched_at=dispatched_at), "parse_mode": "HTML"}).encode()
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
                self.last_outcome = "FAILED"
                return False
            self.last_error = None
            self.last_outcome = "SENT"
            return True
        except HTTPError as exc:
            self.last_error = f"Telegram HTTP {exc.code}"
            self.last_outcome = "FAILED"
        except URLError as exc:
            self.last_error = f"Telegram network error: {exc.reason}"
            self.last_outcome = "UNCERTAIN"
        except (TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
            self.last_error = f"Telegram delivery error: {type(exc).__name__}"
            self.last_outcome = "UNCERTAIN"
        return False


TelegramNotifierAdapter = TelegramNotifier
