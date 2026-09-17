from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import Candlestick
from data.validation import DataValidator


def candle(hour: float, **changes: object) -> Candlestick:
    timestamp = datetime(2026, 9, 17, tzinfo=timezone.utc) + timedelta(hours=hour)
    value = Candlestick("BTCUSDT", "1h", timestamp, timestamp,
                        100.0, 110.0, 90.0, 105.0, 10.0)
    return replace(value, **changes)


def test_valid_stream_is_deterministic_and_not_mutated():
    candles = [candle(0), candle(1), candle(2)]
    before = list(candles)
    validator = DataValidator()
    result = validator.validate_candlesticks(candles)
    assert result.is_valid
    assert result.error_type is None
    assert result == validator.validate_candlesticks(candles)
    assert candles == before


@pytest.mark.parametrize("next_hour", [0, 0.5, 2])
def test_missing_short_or_duplicate_interval(next_hour):
    result = DataValidator().validate_candlesticks([candle(0), candle(next_hour)])
    assert not result.is_valid
    assert result.error_type == "TIMESTAMP_GAP"
    assert result.details == {
        "index": 1, "expected_seconds": 3600, "actual_seconds": next_hour * 3600
    }


@pytest.mark.parametrize("changes", [
    {"high": 80.0}, {"high": 102.0}, {"open": 120.0},
    {"low": 102.0}, {"close": 85.0},
] + [{field: value} for field in ("open", "high", "low", "close")
     for value in (0.0, -1.0, float("nan"), float("inf"))])
def test_invalid_price(changes):
    result = DataValidator().validate_candlesticks([candle(0, **changes)])
    assert not result.is_valid
    assert result.error_type == "INVALID_PRICE"


def test_out_of_order_takes_precedence_over_spacing():
    result = DataValidator().validate_candlesticks([candle(0), candle(2), candle(1)])
    assert not result.is_valid
    assert result.error_type == "OUT_OF_ORDER"


def test_future_leak_defensive_check():
    value = candle(0)
    # Simulate corrupted/deserialized input bypassing the frozen contract guard.
    object.__setattr__(value, "available_at", value.event_time - timedelta(seconds=1))
    result = DataValidator().validate_candlesticks([value])
    assert not result.is_valid
    assert result.error_type == "FUTURE_LEAK_RISK"


@pytest.mark.parametrize("timeframe,minutes", [("15m", 15), ("4h", 240), ("1d", 1440)])
def test_timeframe_duration(timeframe, minutes):
    result = DataValidator().validate_candlesticks([
        candle(0, timeframe=timeframe), candle(minutes / 60, timeframe=timeframe)
    ])
    assert result.is_valid


@pytest.mark.parametrize("timeframe", ["1M", "0h", "unknown", "-1h"])
def test_invalid_timeframe(timeframe):
    result = DataValidator().validate_candlesticks([candle(0, timeframe=timeframe)])
    assert not result.is_valid
    assert result.error_type == "INVALID_TIMEFRAME"


def test_empty_stream():
    result = DataValidator().validate_candlesticks([])
    assert not result.is_valid
    assert result.error_type == "EMPTY_DATA"


@pytest.mark.parametrize("changes", [{"symbol": "ETHUSDT"}, {"timeframe": "4h"}])
def test_mixed_stream(changes):
    result = DataValidator().validate_candlesticks([candle(0), candle(1, **changes)])
    assert not result.is_valid
    assert result.error_type == "MIXED_STREAM"
