from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    ExitPolicy,
    SignalSide,
    TradeManagementPolicy,
    TradeSignal,
)
from engine.backtest import ActiveTradeManager, PartialExitBacktester
from engine.strategy import LiquidityTargetSelector


START = datetime(2026, 9, 18, tzinfo=timezone.utc)


def signal() -> TradeSignal:
    created_at = START + timedelta(minutes=15)
    trigger = Candlestick(
        "BTCUSDT", "15m", START, created_at,
        100.0, 105.0, 95.0, 101.0, 100.0,
    )
    return TradeSignal(
        "BTCUSDT", "15m", SignalSide.BUY,
        100.0, 90.0, 120.0, 2.0, trigger, created_at,
    )


def candle(index: int, *, high: float, low: float, close: float) -> Candlestick:
    event_time = START + timedelta(minutes=15 + index)
    return Candlestick(
        "BTCUSDT", "1m", event_time, event_time + timedelta(minutes=1),
        close, high, low, close, 100.0,
    )


def evaluate(policy, candles):
    item = signal()
    plan = LiquidityTargetSelector().select(
        item, swings=(), pools=(), fvgs=(),
        policy=ExitPolicy.BASELINE, as_of=item.created_at,
    )
    return ActiveTradeManager(commission_rate=0.0).evaluate(
        [item], {PartialExitBacktester.signal_key(item): plan}, candles, policy,
    )


def test_breakeven_arms_only_after_trigger_candle_closes() -> None:
    report = evaluate(
        TradeManagementPolicy.BREAKEVEN_AFTER_1R,
        [
            candle(0, high=101.0, low=99.0, close=100.0),
            candle(1, high=111.0, low=99.0, close=105.0),
            candle(2, high=102.0, low=99.0, close=100.0),
        ],
    )

    trade = report.trades[0]
    assert trade.gross_r == pytest.approx(0.0)
    assert trade.exit_reason == "MANAGED_STOP"
    assert [action.value for action in trade.actions] == ["ARM_BREAKEVEN_NEXT_BAR"]


def test_scale_out_executes_at_1r_then_breakeven_applies_next_bar() -> None:
    report = evaluate(
        TradeManagementPolicy.SCALE_50_AT_1R_THEN_BREAKEVEN,
        [
            candle(0, high=101.0, low=99.0, close=100.0),
            candle(1, high=111.0, low=99.0, close=105.0),
            candle(2, high=102.0, low=99.0, close=100.0),
        ],
    )

    trade = report.trades[0]
    assert trade.gross_r == pytest.approx(0.5)
    assert trade.exit_reason == "MANAGED_STOP"
    assert report.action_counts["SCALE_OUT_1R"] == 1


def test_ratchet_locks_1r_only_on_following_bar() -> None:
    report = evaluate(
        TradeManagementPolicy.LOCK_1R_AFTER_1_5R,
        [
            candle(0, high=101.0, low=99.0, close=100.0),
            candle(1, high=116.0, low=99.0, close=114.0),
            candle(2, high=112.0, low=109.0, close=110.0),
        ],
    )

    trade = report.trades[0]
    # The frozen baseline already realizes half at 1.5R; the remainder exits +1R.
    assert trade.gross_r == pytest.approx(1.25)
    assert trade.exit_reason == "MANAGED_STOP"
    assert report.action_counts["ARM_LOCKED_1R_NEXT_BAR"] == 1


def test_structural_stop_has_priority_over_management_trigger() -> None:
    report = evaluate(
        TradeManagementPolicy.BREAKEVEN_AFTER_1R,
        [
            candle(0, high=101.0, low=99.0, close=100.0),
            candle(1, high=111.0, low=89.0, close=100.0),
        ],
    )

    trade = report.trades[0]
    assert trade.gross_r == pytest.approx(-1.0)
    assert trade.exit_reason == "STOP_LOSS"
    assert trade.actions == ()


def test_static_manager_matches_existing_partial_exit_replay() -> None:
    item = signal()
    plan = LiquidityTargetSelector().select(
        item, swings=(), pools=(), fvgs=(), policy=ExitPolicy.BASELINE,
        as_of=item.created_at,
    )
    candles = [
        candle(0, high=101.0, low=99.0, close=100.0),
        candle(1, high=116.0, low=99.0, close=115.0),
        candle(2, high=121.0, low=110.0, close=120.0),
    ]
    plans = {PartialExitBacktester.signal_key(item): plan}
    legacy = PartialExitBacktester(commission_rate=0.0004).evaluate([item], plans, candles)
    managed = ActiveTradeManager(commission_rate=0.0004).evaluate(
        [item], plans, candles, TradeManagementPolicy.STATIC_BASELINE,
    )

    assert managed.trades[0].gross_r == legacy.trades[0].gross_r
    assert managed.trades[0].fees_r == legacy.trades[0].fees_r
    assert managed.trades[0].realized_r == legacy.trades[0].realized_r


def test_closed_trade_is_invariant_to_future_candle_suffix() -> None:
    prefix = [
        candle(0, high=101.0, low=99.0, close=100.0),
        candle(1, high=111.0, low=99.0, close=105.0),
        candle(2, high=102.0, low=99.0, close=100.0),
    ]
    first = evaluate(TradeManagementPolicy.BREAKEVEN_AFTER_1R, prefix)
    extended = evaluate(
        TradeManagementPolicy.BREAKEVEN_AFTER_1R,
        prefix + [candle(3, high=200.0, low=50.0, close=150.0)],
    )

    assert extended.trades[0] == first.trades[0]
