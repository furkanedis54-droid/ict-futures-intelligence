from datetime import datetime, timedelta, timezone
from decimal import Decimal

from core.domain import Candlestick, SignalSide, TradeSignal
from risk import (
    CostAwareEntryThresholdPolicy,
    ExecutionCostFeasibilityGuard,
    StructuralStopGuard,
)


NOW = datetime(2026, 9, 18, 0, 15, tzinfo=timezone.utc)


def _signal(
    symbol: str,
    side: SignalSide,
    entry: float,
    stop: float,
    target: float,
) -> TradeSignal:
    trigger = Candlestick(
        symbol,
        "15m",
        NOW - timedelta(minutes=15),
        NOW,
        entry,
        max(entry, stop, target),
        min(entry, stop, target),
        target,
        100.0,
    )
    rr = abs(target - entry) / abs(entry - stop)
    return TradeSignal(
        symbol,
        "15m",
        side,
        entry,
        stop,
        target,
        rr,
        trigger,
        NOW,
    )


def test_one_tick_koru_stop_is_vetoed_with_attributable_reason() -> None:
    signal = _signal("KORUUSDT", SignalSide.SELL, 20.62, 20.63, 20.43)

    decision = StructuralStopGuard(min_ticks=3).evaluate(
        signal, Decimal("0.01")
    )

    assert decision.approved is False
    assert decision.reason_code == "STOP_BELOW_MIN_TICKS"
    assert decision.stop_ticks == Decimal("1")


def test_wider_sk_hynix_stop_passes_tick_guard() -> None:
    signal = _signal("SKHYNIXUSDT", SignalSide.BUY, 1312.65, 1311.74, 1321.76)

    decision = StructuralStopGuard(min_ticks=3).evaluate(
        signal, Decimal("0.01")
    )

    assert decision.approved is True
    assert decision.reason_code == "APPROVED"
    assert decision.stop_ticks == Decimal("91")


def test_missing_venue_precision_fails_closed() -> None:
    signal = _signal("KORUUSDT", SignalSide.SELL, 20.62, 20.63, 20.43)

    decision = StructuralStopGuard().evaluate(signal, None)

    assert decision.approved is False
    assert decision.reason_code == "MISSING_PRICE_STEP"


def test_execution_cost_guard_vetoes_cost_larger_than_structural_risk() -> None:
    signal = _signal("BTCUSDT", SignalSide.BUY, 70_000.0, 69_990.0, 70_030.0)

    decision = ExecutionCostFeasibilityGuard().evaluate(signal)

    assert decision.approved is False
    assert decision.reason_code == "EXECUTION_COST_R_EXCEEDS_LIMIT"
    assert decision.estimated_stop_cost_r == Decimal("5.5996")
    assert decision.net_reward_r < 0


def test_execution_cost_guard_approves_wide_stop_with_net_reward() -> None:
    signal = _signal("BTCUSDT", SignalSide.BUY, 70_000.0, 69_000.0, 72_000.0)

    decision = ExecutionCostFeasibilityGuard().evaluate(signal)

    assert decision.approved is True
    assert decision.reason_code == "APPROVED"
    assert decision.estimated_stop_cost_r == Decimal("0.0556")
    assert decision.net_reward_r == Decimal("1.9432")


def test_execution_cost_guard_has_separate_net_reward_veto() -> None:
    signal = _signal("BTCUSDT", SignalSide.BUY, 100.0, 90.0, 110.0)

    decision = ExecutionCostFeasibilityGuard(min_net_reward_r="1.0").evaluate(signal)

    assert decision.approved is False
    assert decision.reason_code == "NET_REWARD_R_BELOW_MINIMUM"
    assert decision.estimated_stop_cost_r < decision.max_stop_cost_r


def test_entry_economics_policy_attributes_gross_rr_before_cost_veto() -> None:
    item = _signal("BTCUSDT", SignalSide.BUY, 100.0, 90.0, 118.0)
    decision = CostAwareEntryThresholdPolicy(
        min_gross_reward_r="2.0",
        max_stop_cost_r="0.001",
        policy_version="entry-economics-test-v1",
    ).evaluate(item)

    assert decision.approved is False
    assert decision.reason_code == "GROSS_REWARD_R_BELOW_MINIMUM"
    assert decision.stage == "RISK_ENTRY_ECONOMICS"


def test_entry_economics_policy_approves_only_when_both_gates_pass() -> None:
    item = _signal("BTCUSDT", SignalSide.BUY, 100.0, 90.0, 120.0)
    decision = CostAwareEntryThresholdPolicy(
        min_gross_reward_r="2.0",
        max_stop_cost_r="0.1",
        policy_version="entry-economics-test-v1",
    ).evaluate(item)

    assert decision.approved is True
    assert decision.reason_code == "APPROVED"
