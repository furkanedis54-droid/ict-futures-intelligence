import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import pytest

from adapters import binance_client
from adapters.live_streamer import BinanceKlineStreamer
from adapters.database import SQLiteTradeJournal
from cli.live_runner import LiveRunner
from core.domain import Candlestick


class _Notifier:
    def send_signal(self, signal) -> bool:
        return True


def _candle(symbol: str, index: int) -> Candlestick:
    event_time = datetime(2026, 9, 18, tzinfo=timezone.utc) + timedelta(
        minutes=15 * index
    )
    return Candlestick(
        symbol=symbol,
        timeframe="15m",
        event_time=event_time,
        available_at=event_time + timedelta(minutes=15),
        open=100.0 + index,
        high=102.0 + index,
        low=99.0 + index,
        close=101.0 + index,
        volume=10.0,
    )


def test_futures_kline_uses_current_market_routed_endpoint() -> None:
    single = BinanceKlineStreamer("BTCUSDT", "15m")
    combined = BinanceKlineStreamer(
        "BTCUSDT", "15m", symbols=["BTCUSDT", "ETHUSDT"]
    )

    assert single.endpoint == (
        "wss://fstream.binance.com/market/ws/btcusdt@kline_15m"
    )
    assert combined.endpoint == (
        "wss://fstream.binance.com/market/stream?streams="
        "btcusdt@kline_15m/ethusdt@kline_15m"
    )


def test_htf_seed_manifest_must_exactly_cover_runtime_universe(tmp_path) -> None:
    streamer = BinanceKlineStreamer(
        "BTCUSDT", "1h", symbols=["BTCUSDT", "ETHUSDT"]
    )
    runner = LiveRunner(
        streamer,
        _Notifier(),
        htf_shadow_config={
            "min_rr": 1.5,
            "min_displacement_body_fraction": 0.6,
            "min_break_extension_fraction": 0.1,
            "max_mss_delay_hours": 24,
            "max_entry_delay_hours": 48,
            "daily_context_is_hard_gate": False,
            "min_sweep_reclaim_ratio": 0.5,
            "confirmation_validity_hours": 24,
            "confirmation_min_rr": 1.5,
            "commission_rate": "0.0004",
            "slippage_rate": "0",
            "max_stop_cost_r": "0.50",
            "min_net_reward_r": "1.0",
            "min_gross_reward_r": "1.5",
            "universe_symbols": ["BTCUSDT", "ETHUSDT"],
        },
    )
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"datasets": {"BTCUSDT": {"path": "unused.csv", "sha256": "x"}}}),
        encoding="utf-8",
    )

    try:
        runner.seed_htf_shadow_history(tmp_path, manifest)
    except ValueError as exc:
        assert "missing=ETHUSDT" in str(exc)
    else:
        raise AssertionError("an incomplete seed manifest must fail closed")


def test_websocket_close_time_is_normalized_to_interval_boundary() -> None:
    event_time = datetime(2026, 9, 18, tzinfo=timezone.utc)
    close_time = event_time + timedelta(minutes=15) - timedelta(milliseconds=1)
    candle = BinanceKlineStreamer.parse_message(
        {
            "data": {
                "k": {
                    "x": True,
                    "s": "BTCUSDT",
                    "i": "15m",
                    "t": int(event_time.timestamp() * 1000),
                    "T": int(close_time.timestamp() * 1000),
                    "o": "100",
                    "h": "102",
                    "l": "99",
                    "c": "101",
                    "v": "10",
                }
            }
        }
    )

    assert candle is not None
    assert candle.available_at == event_time + timedelta(minutes=15)


def test_historical_fetch_keeps_only_closed_bars(monkeypatch) -> None:
    now = datetime(2026, 9, 18, 1, 0, tzinfo=timezone.utc)
    closed = _candle("BTCUSDT", 0)
    open_bar = _candle("BTCUSDT", 4)
    rows = [
        [
            int(candle.event_time.timestamp() * 1000),
            str(candle.open),
            str(candle.high),
            str(candle.low),
            str(candle.close),
            str(candle.volume),
            int((candle.available_at - timedelta(milliseconds=1)).timestamp() * 1000),
        ]
        for candle in (closed, open_bar)
    ]
    captured = {}

    def fake_read(url: str, *, timeout: float, weight: int):
        captured["url"] = url
        captured["weight"] = weight
        return rows

    monkeypatch.setattr(binance_client, "_read_json", fake_read)
    candles = binance_client.fetch_historical_candles(
        "BTCUSDT", "15m", limit=100, now=now
    )

    assert candles == [closed]
    assert "limit=101" in captured["url"]
    assert captured["weight"] == 2


def test_historical_range_fetch_paginates_without_future_or_duplicate_bars(
    monkeypatch,
) -> None:
    start = datetime(2026, 9, 1, tzinfo=timezone.utc)
    items = []
    for index in range(1501):
        event = start + timedelta(hours=index)
        items.append([
            int(event.timestamp() * 1000), "100", "102", "99", "101", "10",
            int((event + timedelta(hours=1) - timedelta(milliseconds=1)).timestamp() * 1000),
        ])
    calls = []
    weights = []

    def fake_read(url: str, *, timeout: float, weight: int):
        calls.append(url)
        weights.append(weight)
        return items[:1500] if len(calls) == 1 else items[1500:]

    monkeypatch.setattr(binance_client, "_read_json", fake_read)
    result = binance_client.fetch_historical_candles_between(
        "BTCUSDT",
        "1h",
        start_at=start,
        end_at=start + timedelta(hours=1501),
    )

    assert len(result) == 1501
    assert result[0].event_time == start
    assert result[-1].event_time == start + timedelta(hours=1500)
    assert len(calls) == 2
    assert weights == [10, 1]
    assert "startTime=" in calls[0]
    assert "endTime=" in calls[0]


def test_exchange_price_steps_are_loaded_from_price_filter(monkeypatch) -> None:
    monkeypatch.setattr(
        binance_client,
        "_read_json",
        lambda *_args, **_kwargs: {
            "symbols": [
                {
                    "symbol": "KORUUSDT",
                    "filters": [
                        {"filterType": "PRICE_FILTER", "tickSize": "0.01000000"}
                    ],
                }
            ]
        },
    )

    steps = binance_client.fetch_price_steps(["KORUUSDT"])

    assert steps == {"KORUUSDT": Decimal("0.01000000")}


def test_current_futures_price_uses_symbol_specific_endpoint(monkeypatch) -> None:
    captured = {}

    def fake_read(url: str, *, timeout: float, weight: int):
        captured["url"] = url
        captured["timeout"] = timeout
        captured["weight"] = weight
        return {"symbol": "BTCUSDT", "price": "123.45"}

    monkeypatch.setattr(binance_client, "_read_json", fake_read)

    assert binance_client.fetch_current_price("btcusdt", timeout=2.5) == 123.45
    assert captured["url"].endswith("ticker/price?symbol=BTCUSDT")
    assert captured["timeout"] == 2.5
    assert captured["weight"] == 1


def test_live_runner_warmup_hydrates_each_symbol_without_signals(monkeypatch) -> None:
    def fake_fetch(symbol: str, interval: str, *, limit: int):
        assert interval == "15m"
        assert limit == 100
        return [_candle(symbol, index) for index in range(8)]

    monkeypatch.setattr("cli.live_runner.fetch_historical_candles", fake_fetch)
    streamer = BinanceKlineStreamer(
        "BTCUSDT", "15m", symbols=["BTCUSDT", "ETHUSDT"]
    )
    runner = LiveRunner(streamer, _Notifier())

    asyncio.run(runner.warm_up())

    assert set(runner.candles_by_symbol) == {"BTCUSDT", "ETHUSDT"}
    assert runner.diagnostics["closed_candles"] == 16
    assert runner.diagnostics["warmup_symbols"] == 2
    assert runner.signal_history == []
    assert runner.warmup_completed_at is not None


def test_live_runner_warmup_bridges_pinned_htf_history_before_merge(
    monkeypatch,
) -> None:
    def hourly(index: int) -> Candlestick:
        event = datetime(2026, 9, 1, tzinfo=timezone.utc) + timedelta(hours=index)
        return Candlestick(
            "BTCUSDT", "1h", event, event + timedelta(hours=1),
            100.0, 102.0, 99.0, 101.0, 10.0,
        )

    recent = [hourly(5), hourly(6)]
    monkeypatch.setattr(
        "cli.live_runner.fetch_historical_candles",
        lambda *_args, **_kwargs: recent,
    )
    bridge_calls = []

    def bridge(*_args, **kwargs):
        bridge_calls.append(kwargs)
        return [hourly(2), hourly(3), hourly(4)]

    monkeypatch.setattr("cli.live_runner.fetch_historical_candles_between", bridge)
    runner = LiveRunner(
        BinanceKlineStreamer("BTCUSDT", "1h"),
        _Notifier(),
        htf_shadow_only=True,
        recovery_queue_max_pending=1,
    )
    runner.htf_shadow_hourly_by_symbol["BTCUSDT"] = [hourly(0), hourly(1)]

    asyncio.run(runner.warm_up(limit=2))

    assert [item.event_time for item in runner.htf_shadow_hourly_by_symbol["BTCUSDT"]] == [
        hourly(index).event_time for index in range(7)
    ]
    assert bridge_calls == [{
        "start_at": hourly(2).event_time,
        "end_at": hourly(5).event_time,
    }]
    assert "quality=RECOVERED" in runner.scan_logs[0]["message"]
    assert runner.recovery_queue is not None
    assert runner.recovery_queue.snapshot()["pending_count"] == 0


def test_live_runner_warmup_fails_symbol_when_htf_bridge_is_incomplete(
    monkeypatch,
) -> None:
    base = datetime(2026, 9, 1, tzinfo=timezone.utc)

    def hourly(index: int) -> Candlestick:
        event = base + timedelta(hours=index)
        return Candlestick(
            "BTCUSDT", "1h", event, event + timedelta(hours=1),
            100.0, 102.0, 99.0, 101.0, 10.0,
        )

    monkeypatch.setattr(
        "cli.live_runner.fetch_historical_candles",
        lambda *_args, **_kwargs: [hourly(5)],
    )
    monkeypatch.setattr(
        "cli.live_runner.fetch_historical_candles_between",
        lambda *_args, **_kwargs: [hourly(2)],
    )
    runner = LiveRunner(
        BinanceKlineStreamer("BTCUSDT", "1h"),
        _Notifier(),
        htf_shadow_only=True,
        recovery_queue_max_pending=1,
    )
    runner.htf_shadow_hourly_by_symbol["BTCUSDT"] = [hourly(0), hourly(1)]

    with pytest.raises(RuntimeError, match="HTF shadow warm-up incomplete"):
        asyncio.run(runner.warm_up(limit=1))

    assert "BTCUSDT" not in runner.candles_by_symbol
    assert "HTF history bridge incomplete" in runner.scan_logs[0]["message"]


def test_market_diagnostic_refresh_preserves_operational_counters() -> None:
    runner = LiveRunner(
        BinanceKlineStreamer("BTCUSDT", "15m"),
        _Notifier(),
        htf_shadow_only=True,
    )
    runner.diagnostics["collector_gaps"] = 3
    runner.diagnostics["htf_depth_snapshots"] = 7
    runner.diagnostics["scheduling_direct_market"] = 11
    candles = [_candle("BTCUSDT", index) for index in range(8)]
    runner.candles_by_symbol["BTCUSDT"] = candles

    runner._update_diagnostics_for_symbol("BTCUSDT", candles)

    assert runner.diagnostics["collector_gaps"] == 3
    assert runner.diagnostics["htf_depth_snapshots"] == 7
    assert runner.diagnostics["scheduling_direct_market"] == 11
    assert runner.diagnostics["closed_candles"] == 8


def test_htf_shadow_only_mode_never_runs_legacy_signal_or_telegram_path() -> None:
    class OneCandleStreamer:
        symbols = ("BTCUSDT",)
        interval = "1h"

        def __init__(self, item):
            self.item = item

        async def stream(self):
            yield self.item

    class CountingNotifier:
        def __init__(self):
            self.calls = 0

        def send_signal(self, _signal):
            self.calls += 1
            return True

    event = datetime(2026, 9, 18, 10, 0, tzinfo=timezone.utc)
    incoming = Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        100.0, 102.0, 99.0, 101.0, 10.0,
    )
    previous = Candlestick(
        "BTCUSDT", "1h", event - timedelta(hours=1), event,
        99.0, 101.0, 98.0, 100.0, 10.0,
    )
    notifier = CountingNotifier()
    runner = LiveRunner(
        OneCandleStreamer(incoming),
        notifier,
        htf_shadow_only=True,
    )
    runner.candles_by_symbol["BTCUSDT"] = [previous]
    observed = []
    runner._update_htf_prospective_shadow = observed.append
    runner.startup_notifications.append((object(), "legacy-id"))

    asyncio.run(runner.run())

    assert observed == [incoming]
    assert notifier.calls == 0
    assert runner.strategy_by_symbol == {}
    assert runner.startup_notifications == []
    assert runner.diagnostics["runner_mode"] == "HTF_SHADOW_ONLY"
    assert "telegram=false" in runner.scan_logs[-1]["message"]


def test_runner_recovers_closed_bar_gap_in_order_and_persists_quality_fact(
    monkeypatch,
) -> None:
    class OneCandleStreamer:
        symbols = ("BTCUSDT",)
        interval = "1h"

        async def stream(self):
            yield incoming

    def hourly(index: int) -> Candlestick:
        event_time = datetime(2026, 9, 19, tzinfo=timezone.utc) + timedelta(
            hours=index
        )
        return Candlestick(
            "BTCUSDT", "1h", event_time, event_time + timedelta(hours=1),
            100.0 + index, 102.0 + index, 99.0 + index, 101.0 + index, 10.0,
        )

    previous, missing_one, missing_two, incoming = (
        hourly(0), hourly(1), hourly(2), hourly(3)
    )
    monkeypatch.setattr(
        "cli.live_runner.fetch_historical_candles",
        lambda *_args, **_kwargs: [previous, missing_one, missing_two, incoming],
    )
    journal = SQLiteTradeJournal(":memory:")
    runner = LiveRunner(
        OneCandleStreamer(), _Notifier(), journal=journal, htf_shadow_only=True
    )
    runner.candles_by_symbol["BTCUSDT"] = [previous]
    observed = []

    def observe(item, *, recovery_mode=False):
        observed.append((item, recovery_mode))

    runner._update_htf_prospective_shadow = observe

    asyncio.run(runner.run())

    assert observed == [
        (missing_one, True),
        (missing_two, True),
        (incoming, False),
    ]
    gaps = journal.all_collection_data_gaps()
    assert len(gaps) == 1
    assert gaps[0]["expected_bars"] == 2
    assert gaps[0]["recovered_bars"] == 2
    assert gaps[0]["status"] == "FULLY_RECOVERED"
    report = journal.forward_shadow_report()
    assert report["data_quality"]["issues"] == {}
    assert report["data_quality"]["gap_summary"] == {
        "total_recorded": 1,
        "by_status": {"FULLY_RECOVERED": 1},
        "unresolved": 0,
    }


def test_runner_records_unrecovered_gap_without_replaying_later_bars(
    monkeypatch,
) -> None:
    class OneCandleStreamer:
        symbols = ("BTCUSDT",)
        interval = "1h"

        async def stream(self):
            yield incoming

    start = datetime(2026, 9, 19, tzinfo=timezone.utc)
    previous = Candlestick(
        "BTCUSDT", "1h", start, start + timedelta(hours=1),
        100, 101, 99, 100, 1,
    )
    incoming = Candlestick(
        "BTCUSDT", "1h", start + timedelta(hours=3), start + timedelta(hours=4),
        103, 104, 102, 103, 1,
    )

    def fail(*_args, **_kwargs):
        raise OSError("REST unavailable")

    monkeypatch.setattr("cli.live_runner.fetch_historical_candles", fail)
    journal = SQLiteTradeJournal(":memory:")
    runner = LiveRunner(
        OneCandleStreamer(), _Notifier(), journal=journal, htf_shadow_only=True
    )
    runner.candles_by_symbol["BTCUSDT"] = [previous]
    observed = []
    runner._update_htf_prospective_shadow = observed.append

    asyncio.run(runner.run())

    assert observed == [incoming]
    gap = journal.all_collection_data_gaps()[0]
    assert gap["status"] == "UNRECOVERED"
    assert gap["expected_bars"] == 2
    assert gap["recovered_bars"] == 0
    report = journal.forward_shadow_report()
    assert report["data_quality"]["issues"] == {
        "UNRESOLVED_COLLECTOR_DATA_GAP": 1,
        "UNRECOVERED_CLOSED_BARS": 2,
    }
