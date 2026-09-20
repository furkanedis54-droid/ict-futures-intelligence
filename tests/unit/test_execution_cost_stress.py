from datetime import datetime, timedelta, timezone

from core.domain import (
    CostStressContext,
    CostStressStatus,
    HTFShadowTradeObservation,
    HTFShadowTradePlan,
    ShadowTradeOutcome,
    SignalSide,
)
from engine.backtest import ExecutionCostStressEngine


START = datetime(2026, 9, 18, 8, tzinfo=timezone.utc)


def plan():
    return HTFShadowTradePlan(
        "trade", "base", "confirmation", "BTCUSDT", SignalSide.BUY,
        100.0, 90.0, 120.0, START, 0.0004, "plan-v1",
    )


def observation(hours=10):
    return HTFShadowTradeObservation(
        "trade", START + timedelta(hours=hours), ShadowTradeOutcome.TAKE_PROFIT,
        2.0, 0.2, 2.0, 0.0088, 1.9912,
    )


def context(fill=1.0):
    return CostStressContext(
        reference_notional=10_000, spread_bps=2.0,
        entry_slippage_bps=1.0, exit_slippage_bps=1.5,
        visible_fill_fraction=fill, funding_rate=0.0001,
        next_funding_at=START + timedelta(hours=4),
    )


def test_cost_multipliers_monotonically_reduce_net_r() -> None:
    engine = ExecutionCostStressEngine("test-v1")
    rows = [engine.project(plan(), observation(), context(), value) for value in (1, 2, 3)]

    assert rows[0].funding_events == 1
    assert rows[0].net_r > rows[1].net_r > rows[2].net_r
    assert rows[2].commission_r == rows[0].commission_r * 3
    assert rows[2].spread_r == rows[0].spread_r * 3


def test_partial_visible_fill_refuses_to_invent_net_r() -> None:
    result = ExecutionCostStressEngine().project(
        plan(), observation(), context(fill=0.4), 1
    )

    assert result.status is CostStressStatus.PARTIAL_VISIBLE_FILL
    assert result.slippage_r is None
    assert result.net_r is None


def test_funding_events_follow_registered_eight_hour_boundaries() -> None:
    engine = ExecutionCostStressEngine()

    before = engine.project(plan(), observation(hours=3), context(), 1)
    after_two = engine.project(plan(), observation(hours=13), context(), 1)

    assert before.funding_events == 0
    assert after_two.funding_events == 2
