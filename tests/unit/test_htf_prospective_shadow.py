from datetime import datetime, timedelta, timezone

from adapters.database import SQLiteTradeJournal
from cli.live_runner import LiveRunner
from core.domain import Candlestick, SignalSide, TradeSignal


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def hourly(index: int, *, open_price=105.0, high=108.0, low=102.0, close=106.0):
    event = START + timedelta(hours=index)
    return Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        open_price, high, low, close, 1.0,
    )


def test_frozen_htf_shadow_arms_then_confirms_without_notifying() -> None:
    class Notifier:
        calls = 0

        def send_signal(self, _signal):
            self.calls += 1
            return True

    class FrozenStrategy:
        def __init__(self, item):
            self.item = item

        def generate_signals(self, _daily, _four_hour, _hourly):
            return (self.item,)

    history = [hourly(index) for index in range(24)]
    trigger = history[-1]
    base = TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        100.0, 90.0, 130.0, 3.0,
        trigger, trigger.available_at,
        setup_type="HTF_D1_4H_SWEEP_MSS_1H_FVG",
    )
    notifier = Notifier()
    journal = SQLiteTradeJournal(":memory:")
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=notifier,
        journal=journal,
        quote_fetcher=lambda _symbol: 100.0,
    )
    runner.htf_shadow_strategy = FrozenStrategy(base)
    runner.candles_by_symbol["BTCUSDT"] = history

    runner._update_htf_prospective_shadow(history[-1])
    rejection = hourly(
        24, open_price=99.0, high=106.0, low=98.0, close=104.0
    )
    runner.candles_by_symbol["BTCUSDT"].append(rejection)
    runner._update_htf_prospective_shadow(rejection)

    events = list(reversed(journal.all_htf_shadow_events()))
    assert [row["event_type"] for row in events] == ["ARMED", "CONFIRMED"]
    assert events[-1]["confirmed_entry"] == 104.0
    assert events[-1]["shadow"] == 1
    assert notifier.calls == 0
    assert runner.diagnostics["htf_shadow_confirmed"] == 1


def test_htf_shadow_event_is_idempotent() -> None:
    journal = SQLiteTradeJournal(":memory:")
    trigger = hourly(0)
    base = TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        100.0, 90.0, 130.0, 3.0,
        trigger, trigger.available_at,
    )

    first = journal.save_htf_shadow_event(
        base,
        event_type="ARMED",
        reason_code="TEST",
        decision_time=base.created_at,
        policy_version="test-v1",
    )
    second = journal.save_htf_shadow_event(
        base,
        event_type="ARMED",
        reason_code="TEST",
        decision_time=base.created_at,
        policy_version="test-v1",
    )

    assert first[1] is True
    assert second == (first[0], False)
    assert len(journal.all_htf_shadow_events()) == 1
