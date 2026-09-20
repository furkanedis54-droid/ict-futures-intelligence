from datetime import datetime, timedelta, timezone

from adapters.database import SQLiteTradeJournal
from cli.live_runner import LiveRunner
from core.domain import (
    Candlestick,
    HTFShadowTradePlan,
    ShadowTradeOutcome,
    SignalSide,
)
from engine.backtest import ProspectiveShadowTradeObserver


START = datetime(2026, 9, 18, 10, 0, tzinfo=timezone.utc)


def plan() -> HTFShadowTradePlan:
    return HTFShadowTradePlan(
        trade_id="trade-1",
        base_signal_id="base-1",
        confirmation_signal_id="confirmation-1",
        symbol="BTCUSDT",
        side=SignalSide.BUY,
        entry_price=100.0,
        stop_loss=90.0,
        take_profit=120.0,
        opened_at=START,
        commission_rate=0.0004,
        policy_version="test-outcome-v1",
    )


def candle(index, *, high, low, close=100.0):
    event = START + timedelta(hours=index)
    return Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        close, high, low, close, 1.0,
    )


def test_open_observation_accumulates_mfe_and_mae() -> None:
    result = ProspectiveShadowTradeObserver().observe(
        plan(), candle(0, high=108.0, low=96.0)
    )

    assert result.outcome is ShadowTradeOutcome.OPEN
    assert result.mfe_r == 0.8
    assert result.mae_r == 0.4
    assert result.net_r is None


def test_target_realizes_structural_reward_net_of_fees() -> None:
    result = ProspectiveShadowTradeObserver().observe(
        plan(),
        candle(1, high=121.0, low=99.0),
        prior_mfe_r=0.8,
        prior_mae_r=0.4,
    )

    assert result.outcome is ShadowTradeOutcome.TAKE_PROFIT
    assert result.gross_r == 2.0
    assert result.net_r < 2.0
    assert result.mfe_r == 2.1
    assert result.mae_r == 0.4


def test_same_bar_stop_target_ambiguity_is_conservative_loss() -> None:
    result = ProspectiveShadowTradeObserver().observe(
        plan(), candle(1, high=121.0, low=89.0)
    )

    assert result.outcome is ShadowTradeOutcome.SAME_BAR_STOP_TARGET_AMBIGUITY
    assert result.gross_r == -1.0
    assert result.net_r < -1.0


def test_journal_restores_only_open_shadow_trade_state() -> None:
    journal = SQLiteTradeJournal(":memory:")
    item = plan()
    journal.save_htf_shadow_trade_plan(item)
    first = ProspectiveShadowTradeObserver().observe(
        item, candle(0, high=108.0, low=96.0)
    )
    journal.save_htf_shadow_trade_observation(first)

    rows = journal.open_htf_shadow_trade_states()
    assert len(rows) == 1
    assert rows[0]["current_mfe_r"] == 0.8
    assert rows[0]["current_mae_r"] == 0.4

    closed = ProspectiveShadowTradeObserver().observe(
        item, candle(1, high=121.0, low=99.0),
        prior_mfe_r=0.8, prior_mae_r=0.4,
    )
    journal.save_htf_shadow_trade_observation(closed)

    assert journal.open_htf_shadow_trade_states() == []


def test_live_runner_restores_and_closes_open_shadow_trade() -> None:
    journal = SQLiteTradeJournal(":memory:")
    journal.save_htf_shadow_trade_plan(plan())
    runner = LiveRunner(
        streamer=type("Streamer", (), {"symbols": ["BTCUSDT"]})(),
        notifier=type("Notifier", (), {})(),
        journal=journal,
        htf_shadow_only=True,
    )

    runner._advance_htf_shadow_positions(candle(1, high=121.0, low=99.0))

    assert runner.htf_shadow_positions == {}
    assert runner.diagnostics["htf_shadow_trades_closed"] == 1
    assert journal.all_htf_shadow_trade_observations()[0]["outcome"] == "TAKE_PROFIT"
