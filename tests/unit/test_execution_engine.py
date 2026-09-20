from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    Order,
    OrderStatus,
    SignalSide,
)
from engine.backtest import ExecutionEngine


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


def candle(
    index: int,
    *,
    open_price: float,
    high: float,
    low: float,
    close: float,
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


def order(side: SignalSide, *, created_at: datetime = START) -> Order:
    if side is SignalSide.BUY:
        stop, target = 90.0, 120.0
    else:
        stop, target = 110.0, 80.0
    return Order(
        order_id=f"order-{side.value.lower()}",
        signal_id=f"signal-{side.value.lower()}",
        symbol="BTCUSDT",
        side=side,
        price=100.0,
        stop_loss=stop,
        take_profit=target,
        created_at=created_at,
    )


def test_buy_limit_fills_when_closed_candle_touches_price() -> None:
    pending = order(SignalSide.BUY)
    market_bar = candle(
        1, open_price=104.0, high=106.0, low=99.0, close=103.0
    )

    filled, event = ExecutionEngine().process_candle(pending, market_bar)

    assert filled.status is OrderStatus.FILLED
    assert filled.fill_price == pending.price
    assert filled.filled_at == market_bar.available_at
    assert filled.commission_paid == pytest.approx(0.04)
    assert event == "ORDER_FILLED"


def test_sell_limit_fills_when_closed_candle_touches_price() -> None:
    pending = order(SignalSide.SELL)
    market_bar = candle(
        1, open_price=96.0, high=101.0, low=94.0, close=98.0
    )

    filled, event = ExecutionEngine().process_candle(pending, market_bar)

    assert filled.status is OrderStatus.FILLED
    assert filled.fill_price == pending.price
    assert filled.filled_at == market_bar.available_at
    assert event == "ORDER_FILLED"


def test_order_remains_pending_without_limit_price_touch() -> None:
    pending = order(SignalSide.BUY)
    market_bar = candle(
        1, open_price=106.0, high=108.0, low=102.0, close=105.0
    )

    unchanged, event = ExecutionEngine().process_candle(pending, market_bar)

    assert unchanged is pending
    assert unchanged.status is OrderStatus.PENDING
    assert event is None


def test_order_cannot_fill_on_its_creation_bar_close() -> None:
    market_bar = candle(
        1, open_price=104.0, high=106.0, low=99.0, close=103.0
    )
    pending = order(SignalSide.BUY, created_at=market_bar.available_at)

    unchanged, event = ExecutionEngine().process_candle(pending, market_bar)

    assert unchanged.status is OrderStatus.PENDING
    assert unchanged.filled_at is None
    assert event is None


def test_order_cannot_use_prices_from_bar_opened_before_placement() -> None:
    market_bar = candle(
        1, open_price=104.0, high=106.0, low=99.0, close=103.0
    )
    pending = order(
        SignalSide.BUY,
        created_at=market_bar.event_time + timedelta(minutes=30),
    )

    unchanged, event = ExecutionEngine().process_candle(pending, market_bar)

    assert unchanged.status is OrderStatus.PENDING
    assert event is None


def test_slippage_and_commission_are_applied_deterministically() -> None:
    pending = order(SignalSide.BUY)
    market_bar = candle(
        1, open_price=104.0, high=106.0, low=99.0, close=103.0
    )
    engine = ExecutionEngine(slippage_pct=0.001, commission_rate=0.0004)

    filled, _ = engine.process_candle(pending, market_bar)

    assert filled.fill_price == pytest.approx(100.1)
    assert filled.commission_paid == pytest.approx(100.1 * 0.0004)


def test_stop_loss_has_priority_when_stop_and_target_share_fill_bar() -> None:
    pending = order(SignalSide.BUY)
    ambiguous_bar = candle(
        1, open_price=105.0, high=121.0, low=89.0, close=105.0
    )

    filled, event = ExecutionEngine().process_candle(pending, ambiguous_bar)

    assert filled.status is OrderStatus.FILLED
    assert event == "ENTRY_BAR_STOP_AMBIGUITY"


def test_filled_order_snapshot_is_immutable() -> None:
    pending = order(SignalSide.BUY)
    market_bar = candle(
        1, open_price=104.0, high=106.0, low=99.0, close=103.0
    )
    filled, _ = ExecutionEngine().process_candle(pending, market_bar)

    with pytest.raises(FrozenInstanceError):
        filled.status = OrderStatus.CANCELLED  # type: ignore[misc]
