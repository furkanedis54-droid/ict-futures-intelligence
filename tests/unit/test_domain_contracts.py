from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import Candlestick, DataValidationResult, SignalSide, TradeSignal


def _candlestick(*, available_at: datetime | None = None) -> Candlestick:
    event_time = datetime(2026, 9, 17, 12, 0, tzinfo=timezone.utc)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=event_time,
        available_at=available_at or event_time,
        open=60_000.0,
        high=61_000.0,
        low=59_500.0,
        close=60_500.0,
        volume=1_250.0,
    )


def test_candlestick_is_immutable() -> None:
    candle = _candlestick()

    with pytest.raises(FrozenInstanceError):
        candle.close = 1.0  # type: ignore[misc]


def test_data_validation_result_is_immutable() -> None:
    result = DataValidationResult(
        is_valid=False,
        error_type="TIMESTAMP_GAP",
        details={"missing_intervals": 1},
    )

    with pytest.raises(FrozenInstanceError):
        result.error_type = "OUTLIER"  # type: ignore[misc]


def test_available_at_may_equal_or_follow_event_time() -> None:
    event_time = datetime(2026, 9, 17, 12, 0, tzinfo=timezone.utc)

    assert _candlestick(available_at=event_time).available_at == event_time
    assert _candlestick(
        available_at=event_time + timedelta(milliseconds=250)
    ).available_at > event_time


def test_available_at_cannot_precede_event_time() -> None:
    event_time = datetime(2026, 9, 17, 12, 0, tzinfo=timezone.utc)

    with pytest.raises(
        ValueError,
        match="available_at must be greater than or equal to event_time",
    ):
        _candlestick(available_at=event_time - timedelta(microseconds=1))


def test_signal_exposes_distinct_scale_out_and_structural_targets() -> None:
    trigger = _candlestick()
    signal = TradeSignal(
        symbol="BTCUSDT",
        timeframe="1h",
        side=SignalSide.BUY,
        entry_price=100.0,
        stop_loss=90.0,
        take_profit=120.0,
        risk_reward_ratio=2.0,
        trigger_candle=trigger,
        created_at=trigger.available_at,
    )

    assert signal.take_profit_1 == 115.0
    assert signal.take_profit_2 == 120.0


@pytest.mark.parametrize("timestamp_field", ["event_time", "available_at"])
def test_candlestick_rejects_naive_timestamps(timestamp_field: str) -> None:
    values = {
        "symbol": "BTCUSDT",
        "timeframe": "1h",
        "event_time": datetime(2026, 9, 17, 12, 0, tzinfo=timezone.utc),
        "available_at": datetime(2026, 9, 17, 12, 0, tzinfo=timezone.utc),
        "open": 60_000.0,
        "high": 61_000.0,
        "low": 59_500.0,
        "close": 60_500.0,
        "volume": 1_250.0,
    }
    values[timestamp_field] = datetime(2026, 9, 17, 12, 0)

    with pytest.raises(ValueError, match=f"{timestamp_field} must be timezone-aware"):
        Candlestick(**values)  # type: ignore[arg-type]
