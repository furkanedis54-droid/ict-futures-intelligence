from datetime import datetime, timezone

from core.domain import (
    BookWalkEstimate,
    HTFShadowTradePlan,
    SchedulingReason,
    SchedulingVerdict,
    SignalSide,
)
from execution import LargeOrderSchedulingPolicy


NOW = datetime(2026, 9, 18, 17, tzinfo=timezone.utc)


def plan():
    return HTFShadowTradePlan(
        "trade", "base", "confirmation", "BTCUSDT", SignalSide.BUY,
        100.0, 90.0, 120.0, NOW, 0.0004, "plan-v1",
    )


def estimate(*, fill=1.0, ratio=0.1, levels=1, slippage=0.5):
    return BookWalkEstimate(
        SignalSide.BUY, 10_000.0, 100.0, 100.0 * fill, fill,
        100.0, 100.0, 100.0, slippage, ratio, levels, 1_000_000.0,
    )


def policy():
    return LargeOrderSchedulingPolicy(
        max_direct_top_ratio=0.25, max_direct_levels=2,
        max_direct_slippage_bps=2.0, policy_version="test-scheduling-v1",
    )


def test_small_low_impact_order_stays_direct_market() -> None:
    result = policy().evaluate(plan(), estimate(), decision_at=NOW)
    assert result.verdict is SchedulingVerdict.DIRECT_MARKET
    assert result.reason_code is SchedulingReason.DIRECT_COST_WITHIN_LIMITS


def test_material_top_level_consumption_nominates_twap() -> None:
    result = policy().evaluate(plan(), estimate(ratio=0.26), decision_at=NOW)
    assert result.verdict is SchedulingVerdict.TWAP_CANDIDATE
    assert result.reason_code is SchedulingReason.TOP_LEVEL_MATERIALITY


def test_slippage_limit_has_priority_over_materiality() -> None:
    result = policy().evaluate(
        plan(), estimate(ratio=0.5, slippage=2.1), decision_at=NOW
    )
    assert result.reason_code is SchedulingReason.DIRECT_SLIPPAGE_LIMIT


def test_partial_visible_fill_vetoes_both_direct_and_twap_claims() -> None:
    result = policy().evaluate(plan(), estimate(fill=0.8), decision_at=NOW)
    assert result.verdict is SchedulingVerdict.VETO_INSUFFICIENT_DEPTH
    assert result.reason_code is SchedulingReason.PARTIAL_VISIBLE_FILL
