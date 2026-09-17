from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    SignalSide,
    SignalStatus,
    TradeSignal,
)
from engine.strategy import SignalRepository


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


def candle(
    index: int,
    *,
    open_price: float = 105.0,
    high: float = 108.0,
    low: float = 102.0,
    close: float = 106.0,
) -> Candlestick:
    event_time = START + timedelta(hours=index)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=event_time,
        available_at=event_time + timedelta(hours=1),
        open=open_price,
        high=high,
        low=low,
        close=close,
        volume=100.0,
    )


def signal(created_index: int = 0) -> TradeSignal:
    trigger = candle(created_index)
    return TradeSignal(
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


def test_adds_and_returns_signals_in_creation_order() -> None:
    repository = SignalRepository()
    later = signal(2)
    earlier = signal(0)

    repository.add_signals([later, earlier])

    assert repository.get_signals_as_of(START + timedelta(hours=4)) == [
        earlier,
        later,
    ]


def test_entry_touch_transitions_signal_to_triggered() -> None:
    repository = SignalRepository()
    pending = signal()
    touch = candle(
        1, open_price=104.0, high=105.0, low=99.0, close=103.0
    )
    repository.add_signals([pending])

    repository.update_signal_statuses([touch])
    triggered = repository.get_signals_as_of(touch.available_at)[0]

    assert triggered.status is SignalStatus.TRIGGERED
    assert triggered.resolved_at == touch.available_at


def test_point_in_time_query_does_not_leak_future_trigger() -> None:
    repository = SignalRepository()
    pending = signal()
    touch = candle(
        2, open_price=104.0, high=105.0, low=99.0, close=103.0
    )
    repository.add_signals([pending])
    repository.update_signal_statuses([touch])

    before_touch = repository.get_signals_as_of(
        START + timedelta(hours=2)
    )[0]
    after_touch = repository.get_signals_as_of(
        touch.available_at
    )[0]

    assert before_touch.status is SignalStatus.PENDING
    assert before_touch.resolved_at is None
    assert after_touch.status is SignalStatus.TRIGGERED
    assert after_touch.resolved_at == touch.available_at


def test_update_as_of_ignores_candles_not_yet_available() -> None:
    repository = SignalRepository()
    pending = signal()
    touch = candle(
        2, open_price=104.0, high=105.0, low=99.0, close=103.0
    )
    repository.add_signals([pending])

    repository.update_signal_statuses(
        [touch], as_of=START + timedelta(hours=2)
    )

    still_pending = repository.get_signals_as_of(touch.available_at)[0]
    assert still_pending.status is SignalStatus.PENDING
    assert still_pending.resolved_at is None

    repository.update_signal_statuses([touch], as_of=touch.available_at)
    updated = repository.get_signals_as_of(touch.available_at)[0]
    assert updated.status is SignalStatus.TRIGGERED


def test_pending_signal_expires_after_configured_closed_bar_ttl() -> None:
    repository = SignalRepository(ttl_bars=2)
    pending = signal()
    bars = [
        candle(1, open_price=105.0, high=108.0, low=102.0, close=106.0),
        candle(2, open_price=106.0, high=109.0, low=101.0, close=107.0),
    ]
    repository.add_signals([pending])

    repository.update_signal_statuses(bars)
    expired = repository.get_signals_as_of(bars[-1].available_at)[0]

    assert expired.status is SignalStatus.EXPIRED
    assert expired.resolved_at == bars[-1].available_at


def test_close_beyond_stop_cancels_untriggered_signal() -> None:
    repository = SignalRepository()
    pending = signal()
    invalidation = candle(
        1, open_price=94.0, high=95.0, low=85.0, close=88.0
    )
    repository.add_signals([pending])

    repository.update_signal_statuses([invalidation])
    cancelled = repository.get_signals_as_of(invalidation.available_at)[0]

    assert cancelled.status is SignalStatus.CANCELLED
    assert cancelled.resolved_at == invalidation.available_at


def test_returned_signal_snapshots_are_immutable() -> None:
    repository = SignalRepository()
    repository.add_signals([signal()])
    returned = repository.get_signals_as_of(START + timedelta(hours=1))[0]

    with pytest.raises(FrozenInstanceError):
        returned.status = SignalStatus.TRIGGERED  # type: ignore[misc]

    stored = repository.get_signals_as_of(START + timedelta(hours=1))[0]
    assert stored.status is SignalStatus.PENDING
