from datetime import datetime, timedelta, timezone

from data.interfaces import BaseDataProvider
from data.mock_provider import MockDataProvider
from data.validation import DataValidator


def test_mock_provider_returns_expected_valid_historical_candles() -> None:
    start = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)
    end = start + timedelta(hours=4)
    provider = MockDataProvider()

    candles = provider.get_historical_candles("BTCUSDT", "1h", start, end)

    assert isinstance(provider, BaseDataProvider)
    assert len(candles) == 4
    assert [candle.event_time for candle in candles] == [
        start + timedelta(hours=index) for index in range(4)
    ]
    assert [candle.available_at for candle in candles] == [
        start + timedelta(hours=index + 1) for index in range(4)
    ]
    assert DataValidator().validate_candlesticks(candles).is_valid


def test_mock_provider_is_deterministic_for_the_same_request() -> None:
    start = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)
    end = start + timedelta(minutes=45)
    provider = MockDataProvider()

    first = provider.get_historical_candles("ETHUSDT", "15m", start, end)
    second = provider.get_historical_candles("ETHUSDT", "15m", start, end)

    assert first == second
    assert len(first) == 3
    assert DataValidator().validate_candlesticks(first).is_valid


def test_latest_candle_uses_latest_closed_timeframe_boundary() -> None:
    now = datetime(2026, 9, 17, 12, 37, tzinfo=timezone.utc)
    provider = MockDataProvider(clock=lambda: now)

    candle = provider.get_latest_candle("BTCUSDT", "1h")

    assert candle is not None
    assert candle.event_time == datetime(2026, 9, 17, 11, 0, tzinfo=timezone.utc)
    assert candle.available_at == datetime(
        2026, 9, 17, 12, 0, tzinfo=timezone.utc
    )
    assert candle.available_at <= now
