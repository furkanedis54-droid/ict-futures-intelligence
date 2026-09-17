from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    Order,
    OrderStatus,
    PortfolioState,
    PositionStatus,
    SignalSide,
)
from engine.backtest import PortfolioTracker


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


def filled_order(side: SignalSide = SignalSide.BUY) -> Order:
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
        created_at=START,
        status=OrderStatus.FILLED,
        filled_at=START + timedelta(hours=1),
        fill_price=100.0,
    )


def fill_candle() -> Candlestick:
    return candle(
        1, open_price=100.0, high=102.0, low=99.0, close=101.0
    )


def test_position_size_uses_balance_risk_and_structural_stop_distance() -> None:
    tracker = PortfolioTracker(initial_balance=10_000.0, risk_per_trade_pct=0.01)

    position = tracker.open_position(filled_order(), fill_candle())

    assert position.size == pytest.approx(10.0)
    assert position.entry_price == 100.0
    assert position.status is PositionStatus.OPEN
    assert position.opened_at == START + timedelta(hours=1)


def test_take_profit_closes_position_and_increases_balance() -> None:
    tracker = PortfolioTracker(initial_balance=10_000.0, risk_per_trade_pct=0.01)
    position = tracker.open_position(filled_order(), fill_candle())
    tp_bar = candle(
        2, open_price=110.0, high=121.0, low=108.0, close=118.0
    )

    state = tracker.update_portfolio(tp_bar)

    assert position.status is PositionStatus.OPEN
    assert state.balance == pytest.approx(10_200.0)
    assert state.equity == pytest.approx(10_200.0)
    assert state.open_positions == ()
    assert tracker.history[-1] is state


def test_stop_loss_closes_position_and_decreases_balance() -> None:
    tracker = PortfolioTracker(initial_balance=10_000.0, risk_per_trade_pct=0.01)
    tracker.open_position(filled_order(), fill_candle())
    sl_bar = candle(
        2, open_price=95.0, high=97.0, low=89.0, close=94.0
    )

    state = tracker.update_portfolio(sl_bar)

    assert state.balance == pytest.approx(9_900.0)
    assert state.equity == pytest.approx(9_900.0)
    assert state.open_positions == ()


def test_sl_has_priority_over_tp_on_ambiguous_closed_candle() -> None:
    tracker = PortfolioTracker()
    tracker.open_position(filled_order(), fill_candle())
    ambiguous_bar = candle(
        2, open_price=105.0, high=121.0, low=89.0, close=105.0
    )

    state = tracker.update_portfolio(ambiguous_bar)

    assert state.balance == pytest.approx(9_900.0)


def test_future_candle_does_not_mutate_prior_portfolio_state() -> None:
    tracker = PortfolioTracker()
    tracker.open_position(filled_order(), fill_candle())
    mark_bar = candle(
        2, open_price=105.0, high=108.0, low=102.0, close=106.0
    )

    historical_state = tracker.update_portfolio(mark_bar)
    future_bar = candle(
        3, open_price=106.0, high=121.0, low=104.0, close=119.0
    )
    future_state = tracker.update_portfolio(future_bar)

    assert historical_state.timestamp == mark_bar.available_at
    assert historical_state.balance == pytest.approx(10_000.0)
    assert len(historical_state.open_positions) == 1
    assert future_state.timestamp == future_bar.available_at
    assert future_state.balance == pytest.approx(10_200.0)
    assert tracker.history[0] == historical_state


def test_position_and_portfolio_state_are_immutable() -> None:
    tracker = PortfolioTracker()
    position = tracker.open_position(filled_order(), fill_candle())
    state = tracker.update_portfolio(
        candle(2, open_price=105.0, high=108.0, low=102.0, close=106.0)
    )

    with pytest.raises(FrozenInstanceError):
        position.size = 1.0  # type: ignore[misc]
    with pytest.raises(FrozenInstanceError):
        state.balance = 0.0  # type: ignore[misc]
    assert isinstance(state, PortfolioState)
