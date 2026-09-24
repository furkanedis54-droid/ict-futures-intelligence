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

        def generate_signals(
            self, _daily, _four_hour, _hourly, *, new_entry_at=None
        ):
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


def test_steady_state_skips_full_strategy_when_latest_bar_cannot_create_fvg() -> None:
    class FastStrategy:
        supports_latest_entry_fast_path = True
        calls = 0

        def generate_signals(self, *_args, **_kwargs):
            self.calls += 1
            return ()

    history = [hourly(index) for index in range(24)]
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=type("Notifier", (), {})(),
    )
    strategy = FastStrategy()
    runner.htf_shadow_strategy = strategy
    runner.candles_by_symbol["BTCUSDT"] = history

    runner._update_htf_prospective_shadow(history[-1])

    assert strategy.calls == 0
    assert runner.diagnostics["htf_shadow_failures"] == 0


def test_active_candidate_forces_full_restore_even_without_new_fvg() -> None:
    history = [hourly(index) for index in range(24)]
    trigger = history[-2]
    base = TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        100.0, 90.0, 130.0, 3.0,
        trigger, trigger.available_at,
        setup_type="HTF_D1_4H_SWEEP_MSS_1H_FVG",
    )

    class FastStrategy:
        supports_latest_entry_fast_path = True
        calls = 0

        def generate_signals(self, *_args, **kwargs):
            self.calls += 1
            assert "new_entry_at" not in kwargs
            return (base,)

    journal = SQLiteTradeJournal(":memory:")
    journal.save_htf_shadow_event(
        base,
        event_type="ARMED",
        reason_code="TEST",
        decision_time=base.created_at,
        policy_version="test-v1",
    )
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=type("Notifier", (), {})(),
        journal=journal,
    )
    strategy = FastStrategy()
    runner.htf_shadow_strategy = strategy
    runner.candles_by_symbol["BTCUSDT"] = history

    runner._update_htf_prospective_shadow(history[-1])

    assert strategy.calls == 1
    assert runner.htf_shadow_armed


def test_strategy_liveness_records_intentional_prefilter_skip() -> None:
    class FastStrategy:
        supports_latest_entry_fast_path = True
        policy_version = "strategy-v1"

        def generate_signals(self, *_args, **_kwargs):
            raise AssertionError("prefilter-clear hour must not run full strategy")

    history = [hourly(index) for index in range(24)]
    journal = SQLiteTradeJournal(":memory:")
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=object(),
        journal=journal,
        strategy_evaluation_config={
            "enabled": True,
            "cohort_id": "COHORT-100",
            "policy_version": "liveness-v1",
        },
    )
    runner.htf_shadow_strategy = FastStrategy()
    runner.candles_by_symbol["BTCUSDT"] = history
    try:
        runner._update_htf_prospective_shadow(history[-1])
        rows = journal.all_htf_strategy_evaluations()
    finally:
        journal.close()

    assert len(rows) == 1
    assert rows[0]["status"] == "PREFILTER_NO_NEW_FVG"
    assert rows[0]["quality"] == "LIVE"
    assert rows[0]["strategy_policy_version"] == "strategy-v1"
    assert runner.diagnostics["strategy_evaluation_observations"] == 1


def test_strategy_liveness_persists_pipeline_error_without_raising() -> None:
    class BrokenStrategy:
        supports_latest_entry_fast_path = False
        policy_version = "strategy-v1"

        def generate_signals(self, *_args, **_kwargs):
            raise RuntimeError("broken strategy")

    history = [hourly(index) for index in range(48)]
    journal = SQLiteTradeJournal(":memory:")
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=object(),
        journal=journal,
        strategy_evaluation_config={
            "enabled": True,
            "cohort_id": "COHORT-100",
            "policy_version": "liveness-v1",
        },
    )
    runner.htf_shadow_strategy = BrokenStrategy()
    runner.candles_by_symbol["BTCUSDT"] = history
    try:
        runner._update_htf_prospective_shadow(history[-1])
        rows = journal.all_htf_strategy_evaluations()
    finally:
        journal.close()

    assert len(rows) == 1
    assert rows[0]["status"] == "PIPELINE_ERROR"
    assert rows[0]["error_type"] == "RuntimeError"
    assert runner.diagnostics["htf_shadow_failures"] == 1
