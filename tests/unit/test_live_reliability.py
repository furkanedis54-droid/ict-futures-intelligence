from datetime import datetime, timedelta, timezone
from urllib.error import URLError

from adapters.database import SQLiteTradeJournal
from adapters.telegram_notifier import TelegramNotifier
from cli.live_runner import LiveRunner
from core.domain import Candlestick, SignalSide, TradeSignal
from engine.journal import OutcomeChecker


START = datetime(2026, 9, 18, tzinfo=timezone.utc)


def signal(created_at: datetime = START) -> TradeSignal:
    trigger = Candlestick(
        "BTCUSDT",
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
        "BTCUSDT",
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


def test_telegram_signal_message_is_clear_and_contains_execution_levels() -> None:
    message = TelegramNotifier(token="token", chat_id="chat").format_signal(signal())

    assert "ICT KINGS" in message
    assert "BTCUSDT · LONG" in message
    assert "Yapısal Stop" in message
    assert "2.00R" in message
    assert "Kapalı mum teyidi" in message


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
