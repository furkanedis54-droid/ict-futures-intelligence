import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from adapters import binance_client
from adapters.live_streamer import BinanceKlineStreamer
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

    def fake_read(url: str, *, timeout: float):
        captured["url"] = url
        return rows

    monkeypatch.setattr(binance_client, "_read_json", fake_read)
    candles = binance_client.fetch_historical_candles(
        "BTCUSDT", "15m", limit=100, now=now
    )

    assert candles == [closed]
    assert "limit=101" in captured["url"]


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
