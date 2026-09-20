from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    PerformanceMetrics,
    PortfolioState,
    Position,
    PositionSide,
    PositionStatus,
    SignalSide,
    TradeSignal,
)
from engine.backtest import DeterministicBacktestEngine, compute_metrics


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


def closed_position(
    position_id: str,
    pnl: float,
    *,
    opened_index: int,
    closed_index: int,
) -> Position:
    return Position(
        position_id=position_id,
        symbol="BTCUSDT",
        side=PositionSide.LONG,
        entry_price=100.0,
        size=10.0,
        stop_loss=90.0,
        take_profit=120.0,
        opened_at=START + timedelta(hours=opened_index),
        closed_at=START + timedelta(hours=closed_index),
        exit_price=100.0 + pnl / 10.0,
        status=PositionStatus.CLOSED,
        realized_pnl=pnl,
    )


def state(timestamp_index: int, equity: float) -> PortfolioState:
    return PortfolioState(
        timestamp=START + timedelta(hours=timestamp_index),
        balance=equity,
        equity=equity,
        free_margin=equity,
        open_positions=(),
    )


def test_metrics_drawdown_profit_factor_and_expectancy_are_deterministic() -> None:
    positions = [
        closed_position("win", 200.0, opened_index=1, closed_index=2),
        closed_position("loss", -100.0, opened_index=3, closed_index=4),
    ]
    curve = [
        state(0, 10_000.0),
        state(1, 10_200.0),
        state(2, 9_900.0),
        state(3, 10_100.0),
    ]

    metrics = compute_metrics(curve, positions)

    assert metrics.total_trades == 2
    assert metrics.winning_trades == 1
    assert metrics.losing_trades == 1
    assert metrics.win_rate == pytest.approx(0.5)
    assert metrics.profit_factor == pytest.approx(2.0)
    assert metrics.net_profit == pytest.approx(100.0)
    assert metrics.max_drawdown_amount == pytest.approx(300.0)
    assert metrics.max_drawdown_pct == pytest.approx(300.0 / 10_200.0)
    assert metrics.expectancy_r == pytest.approx(0.5)


class OneShotStrategy:
    """Test strategy proving the orchestrator supplies only candle prefixes."""

    def __init__(self, signal: TradeSignal) -> None:
        self.signal = signal
        self.prefix_lengths: list[int] = []
        self.as_of_values: list[datetime] = []

    def generate_signals(self, candles, sweeps, breaks, fvgs, obs, as_of=None):
        self.prefix_lengths.append(len(candles))
        self.as_of_values.append(as_of)
        if as_of is not None and as_of >= self.signal.created_at:
            return [self.signal]
        return []


def test_backtest_runs_one_candle_at_a_time_and_executes_trade() -> None:
    trigger = candle(
        0, open_price=101.0, high=103.0, low=99.0, close=102.0
    )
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
    strategy = OneShotStrategy(signal)
    candles = [
        trigger,
        candle(1, open_price=101.0, high=105.0, low=99.0, close=103.0),
        candle(2, open_price=110.0, high=121.0, low=108.0, close=118.0),
    ]

    engine = DeterministicBacktestEngine(
        strategy_engine=strategy,
        initial_balance=10_000.0,
        risk_per_trade_pct=0.01,
    )
    result = engine.run_backtest(candles)

    assert strategy.prefix_lengths == [1, 2, 3]
    assert strategy.as_of_values == [item.available_at for item in candles]
    assert len(result.generated_signals) == 1
    assert len(result.executed_trades) == 1
    assert result.executed_trades[0].status is PositionStatus.CLOSED
    assert result.metrics.net_profit == pytest.approx(200.0)
    assert result.equity_curve[-1].balance == pytest.approx(10_200.0)
    assert set(engine.last_exit_policy_reports) == {
        "BASELINE",
        "VARIANT_A",
        "VARIANT_B",
    }
    assert all(
        len(report.trades) == len(result.executed_trades)
        for report in engine.last_exit_policy_reports.values()
    )
    assert engine.last_diagnostics == {
        "raw_po3_signals": 1,
        "htf_filtered": 0,
        "rr_filtered": 0,
        "stop_filtered": 0,
        "cost_filtered": 0,
        "entry_bar_stop_ambiguities": 0,
        "pending_order_expired": 0,
        "pending_order_invalidated": 0,
        "alpha_filtered": 0,
        "swing_highs": 0,
        "swing_lows": 0,
        "liquidity_sweeps": 0,
        "mss_events": 0,
    }


def test_pending_order_expires_before_a_late_limit_touch() -> None:
    trigger = candle(0, open_price=101.0, high=104.0, low=101.0, close=103.0)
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
    engine = DeterministicBacktestEngine(
        strategy_engine=OneShotStrategy(signal),
        pending_order_max_age_bars=1,
        pending_order_policy_version="test-ttl-1bar-v1",
    )

    result = engine.run_backtest(
        [
            trigger,
            candle(1, open_price=104.0, high=106.0, low=102.0, close=105.0),
            candle(2, open_price=103.0, high=104.0, low=99.0, close=101.0),
        ]
    )

    assert result.executed_trades == ()
    assert engine.last_diagnostics["pending_order_expired"] == 1
    assert len(engine.last_order_expiries) == 1
    expiry = engine.last_order_expiries[0]
    assert expiry.reason_code == "MAX_PENDING_AGE_EXCEEDED"
    assert expiry.stage == "EXECUTION_PENDING_ORDER_LIFECYCLE"
    assert expiry.expires_at == trigger.available_at + timedelta(hours=1)


def test_backtest_applies_same_tick_stop_guard_as_live() -> None:
    trigger = candle(0, open_price=101.0, high=103.0, low=99.0, close=102.0)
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
    engine = DeterministicBacktestEngine(
        strategy_engine=OneShotStrategy(signal),
        price_step="10",
        min_stop_ticks=3,
    )

    result = engine.run_backtest(
        [trigger, candle(1, open_price=101.0, high=121.0, low=89.0, close=110.0)]
    )

    assert result.generated_signals == ()
    assert engine.last_diagnostics["stop_filtered"] == 1


def test_backtest_applies_execution_cost_veto_before_order_creation() -> None:
    trigger = candle(
        0,
        open_price=70_000.0,
        high=70_030.0,
        low=69_990.0,
        close=70_010.0,
    )
    signal = TradeSignal(
        symbol="BTCUSDT",
        timeframe="1h",
        side=SignalSide.BUY,
        entry_price=70_000.0,
        stop_loss=69_990.0,
        take_profit=70_030.0,
        risk_reward_ratio=3.0,
        trigger_candle=trigger,
        created_at=trigger.available_at,
    )
    engine = DeterministicBacktestEngine(strategy_engine=OneShotStrategy(signal))

    result = engine.run_backtest(
        [
            trigger,
            candle(
                1,
                open_price=70_010.0,
                high=70_020.0,
                low=69_995.0,
                close=70_005.0,
            ),
        ]
    )

    assert result.generated_signals == ()
    assert result.executed_trades == ()
    assert engine.last_diagnostics["cost_filtered"] == 1
    assert len(engine.last_cost_rejections) == 1
    rejection = engine.last_cost_rejections[0]
    assert rejection.stage == "EXECUTION_COST_FEASIBILITY"
    assert rejection.reason_code == "EXECUTION_COST_R_EXCEEDS_LIMIT"
    assert rejection.decision_time == signal.created_at


def test_exit_policy_reports_exclude_signals_that_never_filled() -> None:
    trigger = candle(0, open_price=101.0, high=103.0, low=99.0, close=102.0)
    signal = TradeSignal(
        symbol="BTCUSDT",
        timeframe="1h",
        side=SignalSide.BUY,
        entry_price=90.0,
        stop_loss=80.0,
        take_profit=110.0,
        risk_reward_ratio=2.0,
        trigger_candle=trigger,
        created_at=trigger.available_at,
    )
    engine = DeterministicBacktestEngine(strategy_engine=OneShotStrategy(signal))

    result = engine.run_backtest([trigger])

    assert len(result.generated_signals) == 1
    assert result.executed_trades == ()
    assert engine.last_exit_policy_reports == {}


def test_backtest_books_entry_bar_stop_conservatively() -> None:
    trigger = candle(0, open_price=101.0, high=103.0, low=99.0, close=102.0)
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
    engine = DeterministicBacktestEngine(strategy_engine=OneShotStrategy(signal))

    result = engine.run_backtest(
        [trigger, candle(1, open_price=100.0, high=121.0, low=89.0, close=105.0)]
    )

    assert len(result.executed_trades) == 1
    assert result.executed_trades[0].status is PositionStatus.CLOSED
    assert result.executed_trades[0].opened_at == result.executed_trades[0].closed_at
    assert result.executed_trades[0].realized_pnl == pytest.approx(-100.0)
    assert result.equity_curve[-1].balance == pytest.approx(9_900.0)
    assert engine.last_diagnostics["entry_bar_stop_ambiguities"] == 1


def test_backtest_rejects_non_chronological_candles_without_future_repair() -> None:
    candles = [
        candle(1, open_price=100.0, high=102.0, low=98.0, close=101.0),
        candle(0, open_price=101.0, high=103.0, low=99.0, close=100.0),
    ]

    with pytest.raises(ValueError, match="OUT_OF_ORDER"):
        DeterministicBacktestEngine().run_backtest(candles)


def test_result_contract_is_immutable() -> None:
    result = DeterministicBacktestEngine().run_backtest(
        [candle(0, open_price=100.0, high=102.0, low=98.0, close=101.0)]
    )

    assert isinstance(result.metrics, PerformanceMetrics)
    with pytest.raises(AttributeError):
        result.equity_curve.append(state(1, 10_000.0))  # type: ignore[attr-defined]
