from datetime import datetime, timedelta, timezone
from decimal import Decimal
from urllib.error import URLError

from adapters.database import SQLiteTradeJournal
from adapters.symbol_display import display_symbol
from adapters.telegram_notifier import TelegramNotifier
from adapters.web_api import _signal_json
from cli.live_runner import LiveRunner
from core.domain import Candlestick, SignalSide, TradeSignal
from engine.journal import OutcomeChecker


START = datetime(2026, 9, 18, tzinfo=timezone.utc)


def test_journal_waits_out_transient_sqlite_locks() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        busy_timeout = journal.connection.execute("PRAGMA busy_timeout").fetchone()[0]
        assert busy_timeout == SQLiteTradeJournal.BUSY_TIMEOUT_MILLISECONDS
        assert busy_timeout == 30_000
    finally:
        journal.close()


def signal(created_at: datetime = START, symbol: str = "BTCUSDT") -> TradeSignal:
    trigger = Candlestick(
        symbol,
        "15m",
        created_at - timedelta(minutes=15),
        created_at,
        102.0,
        104.0,
        101.0,
        103.0,
        10.0,
    )
    return TradeSignal(
        symbol,
        "15m",
        SignalSide.BUY,
        100.0,
        90.0,
        120.0,
        2.0,
        trigger,
        created_at,
    )


def candle(index: int, low: float, high: float) -> Candlestick:
    event_time = START + timedelta(minutes=15 * index)
    return Candlestick(
        "BTCUSDT",
        "15m",
        event_time,
        event_time + timedelta(minutes=15),
        105.0,
        high,
        low,
        105.0,
        10.0,
    )


def test_outcome_checker_requires_entry_before_counting_tp_or_sl() -> None:
    journal = SQLiteTradeJournal(":memory:")
    item = signal()
    signal_id = journal.save_signal(item)
    checker = OutcomeChecker(journal, ttl_bars=4)

    checker.process_candle(candle(1, 101.0, 125.0))
    assert journal.pending_signals()[0]["status"] == "PENDING"
    assert journal.pending_signals()[0]["entry_triggered_at"] is None

    checker.process_candle(candle(2, 99.0, 110.0))
    assert journal.pending_signals()[0]["entry_triggered_at"] is not None

    checker.process_candle(candle(3, 89.0, 105.0))
    row = journal.all_signals()[0]
    assert row["id"] == signal_id
    assert row["status"] == "LOSS"


def test_outcome_checker_expires_unfilled_signal() -> None:
    journal = SQLiteTradeJournal(":memory:")
    journal.save_signal(signal())
    checker = OutcomeChecker(journal, ttl_bars=2)

    checker.process_candle(candle(1, 101.0, 110.0))
    checker.process_candle(candle(2, 101.0, 110.0))

    assert journal.all_signals()[0]["status"] == "EXPIRED"


def test_telegram_network_failure_is_observable_and_does_not_raise(monkeypatch) -> None:
    notifier = TelegramNotifier(token="token", chat_id="chat")

    def fail(*args, **kwargs):
        raise URLError("offline")

    monkeypatch.setattr("adapters.telegram_notifier.urlopen", fail)

    assert notifier.send_signal(signal()) is False
    assert "network error" in notifier.last_error.lower()
    assert notifier.last_outcome == "UNCERTAIN"


def test_telegram_signal_message_is_clear_and_contains_execution_levels() -> None:
    message = TelegramNotifier(
        token="token",
        chat_id="chat",
        price_steps={"BTCUSDT": Decimal("0.01")},
    ).format_signal(signal(), dispatched_at=START + timedelta(milliseconds=125))

    assert "ICT KINGS" in message
    assert "BTCUSDT · LONG" in message
    assert "LIMIT · geri çekilme bekle" in message
    assert "Giriş: <code>100.00</code>" in message
    assert "TP1: <code>115.00</code>" in message
    assert "TP2: <code>120.00</code>" in message
    assert "2.00R" in message
    assert "125 ms" in message
    assert "Market fiyatını kovalama" in message


def test_journal_claim_prevents_duplicate_setup_notification() -> None:
    journal = SQLiteTradeJournal(":memory:")
    item = signal()
    alternate = TradeSignal(
        "BTCUSDT",
        "15m",
        SignalSide.BUY,
        101.0,
        91.0,
        121.0,
        2.0,
        item.trigger_candle,
        item.created_at,
    )

    first_id, first_inserted = journal.save_signal_if_new(item)
    second_id, second_inserted = journal.save_signal_if_new(alternate)

    assert first_id == second_id
    assert first_inserted is True
    assert second_inserted is False
    assert len(journal.all_signals()) == 1


def test_restart_does_not_reemit_historical_signal() -> None:
    old = signal(START)
    current = signal(START + timedelta(minutes=15))

    result = LiveRunner._current_bar_signals(
        [old, current], START + timedelta(minutes=15)
    )

    assert result == [current]


def test_failed_async_delivery_is_persisted_without_raising() -> None:
    class FailedNotifier:
        configured = True
        last_error = "delivery unavailable"

        def send_signal(self, item) -> bool:
            return False

    journal = SQLiteTradeJournal(":memory:")
    item = signal()
    signal_id = journal.save_signal(item)

    runner = object.__new__(LiveRunner)
    runner.notifier = FailedNotifier()
    runner.journal = journal
    runner.diagnostics = {"telegram_sent": 0, "telegram_failed": 0}
    runner.scan_logs = []
    runner.notification_statuses = {}

    import asyncio

    assert asyncio.run(runner._deliver_notification(item, signal_id)) is False
    row = journal.all_signals()[0]
    assert row["notification_status"] == "FAILED"
    assert runner.diagnostics["telegram_failed"] == 1


def test_ambiguous_delivery_is_attempted_once_and_never_retried() -> None:
    class UncertainNotifier:
        configured = True
        last_error = "Telegram delivery error: TimeoutError"
        last_outcome = "UNCERTAIN"

        def __init__(self) -> None:
            self.calls = 0

        def send_signal(self, item) -> bool:
            self.calls += 1
            return False

    journal = SQLiteTradeJournal(":memory:")
    item = signal()
    signal_id = journal.save_signal(item)
    notifier = UncertainNotifier()
    runner = object.__new__(LiveRunner)
    runner.notifier = notifier
    runner.journal = journal
    runner.diagnostics = {
        "telegram_sent": 0,
        "telegram_failed": 0,
        "telegram_uncertain": 0,
    }
    runner.scan_logs = []
    runner.notification_statuses = {}

    import asyncio

    assert asyncio.run(runner._deliver_notification(item, signal_id)) is False
    row = journal.all_signals()[0]
    assert notifier.calls == 1
    assert row["notification_status"] == "UNCERTAIN"
    assert runner.diagnostics["telegram_uncertain"] == 1
    assert "AMBIGUOUS_RESPONSE_NO_RETRY" in runner.scan_logs[-1]["message"]


def test_delivery_shadow_records_fresh_quote_without_vetoing_telegram(monkeypatch) -> None:
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            value = START + timedelta(minutes=1)
            return value if tz is not None else value.replace(tzinfo=None)

    monkeypatch.setattr("cli.live_runner.datetime", FrozenDateTime)

    class SentNotifier:
        last_error = None
        last_outcome = "SENT"

        def send_signal(self, item) -> bool:
            return True

    journal = SQLiteTradeJournal(":memory:")
    item = signal()
    signal_id = journal.save_signal(item)
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=SentNotifier(),
        journal=journal,
        quote_fetcher=lambda _symbol: 102.0,
    )
    runner.candles_by_symbol[item.symbol] = [item.trigger_candle]

    import asyncio

    assert asyncio.run(runner._deliver_notification(item, signal_id)) is True
    rows = journal.all_shadow_delivery_assessments()
    assert len(rows) == 1
    assert rows[0]["stage"] == "ACTIONABLE"
    assert rows[0]["reason_code"] == "ENTRY_ACTIONABLE"
    assert rows[0]["entry_policy"] == "PROXIMAL_EDGE"
    assert rows[0]["shadow"] == 1
    assert journal.all_signals()[0]["notification_status"] == "SENT"


def test_delivery_shadow_failure_does_not_block_telegram() -> None:
    class SentNotifier:
        last_error = None
        last_outcome = "SENT"

        def send_signal(self, item) -> bool:
            return True

    def failed_quote(_symbol):
        raise OSError("quote unavailable")

    journal = SQLiteTradeJournal(":memory:")
    item = signal()
    signal_id = journal.save_signal(item)
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=SentNotifier(),
        journal=journal,
        quote_fetcher=failed_quote,
    )

    import asyncio

    assert asyncio.run(runner._deliver_notification(item, signal_id)) is True
    assert journal.all_shadow_delivery_assessments() == []
    assert runner.diagnostics["shadow_delivery_failures"] == 1
    assert journal.all_signals()[0]["notification_status"] == "SENT"


def test_unicode_exchange_symbol_uses_display_alias_without_changing_identity() -> None:
    canonical = "龙虾USDT"
    item = signal(symbol=canonical)
    notifier = TelegramNotifier(
        token="token",
        chat_id="chat",
        price_steps={canonical: Decimal("0.01")},
    )

    message = notifier.format_signal(item, dispatched_at=START)
    payload = _signal_json(item)

    assert display_symbol(canonical) == "LOBSTERUSDT"
    assert "LOBSTERUSDT" in message
    assert canonical not in message
    assert payload["symbol"] == canonical
    assert payload["display_symbol"] == "LOBSTERUSDT"
