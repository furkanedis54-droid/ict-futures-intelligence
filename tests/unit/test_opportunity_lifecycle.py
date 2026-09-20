from datetime import datetime, timedelta, timezone

from core.domain import (
    Candlestick,
    OpportunityReason,
    OpportunityStage,
    SignalSide,
    TradeSignal,
)
from engine.strategy import OpportunityDeliveryPolicy


START = datetime(2026, 9, 18, tzinfo=timezone.utc)


def signal() -> TradeSignal:
    trigger = Candlestick(
        "BTCUSDT", "1h", START, START + timedelta(hours=1),
        105.0, 108.0, 102.0, 106.0, 10.0,
    )
    return TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        100.0, 90.0, 130.0, 3.0,
        trigger, START + timedelta(hours=1),
        setup_type="HTF_SWEEP_H1_RETRACE",
    )


def candle(index: int, *, high: float, low: float, close: float) -> Candlestick:
    event_time = START + timedelta(hours=1, minutes=index)
    return Candlestick(
        "BTCUSDT", "1m", event_time, event_time + timedelta(minutes=1),
        close, high, low, close, 1.0,
    )


def policy() -> OpportunityDeliveryPolicy:
    return OpportunityDeliveryPolicy(
        max_entry_distance_r=0.25,
        validity_window=timedelta(hours=8),
        policy_version="delivery-lifecycle-test-v1",
    )


def test_nearby_untouched_entry_is_actionable() -> None:
    result = policy().assess(
        signal(), [], current_price=102.0,
        evaluated_at=START + timedelta(hours=1, minutes=1),
    )

    assert result.stage is OpportunityStage.ACTIONABLE
    assert result.reason_code is OpportunityReason.ENTRY_ACTIONABLE
    assert result.entry_distance_r == 0.2


def test_far_untouched_entry_remains_armed_for_retrace() -> None:
    result = policy().assess(
        signal(), [], current_price=106.0,
        evaluated_at=START + timedelta(hours=1, minutes=1),
    )

    assert result.stage is OpportunityStage.ARMED
    assert result.reason_code is OpportunityReason.WAITING_FOR_RETRACE


def test_entry_touched_before_assessment_is_missed_not_actionable() -> None:
    item = candle(1, high=103.0, low=99.0, close=102.0)
    result = policy().assess(
        signal(), [item], current_price=104.0, evaluated_at=item.available_at,
    )

    assert result.stage is OpportunityStage.MISSED
    assert result.entry_touched_at == item.available_at


def test_structural_invalidation_has_priority_over_entry_touch() -> None:
    item = candle(1, high=103.0, low=89.0, close=92.0)
    result = policy().assess(
        signal(), [item], current_price=92.0, evaluated_at=item.available_at,
    )

    assert result.stage is OpportunityStage.INVALIDATED
    assert result.reason_code is OpportunityReason.STRUCTURAL_INVALIDATION_TOUCHED


def test_untouched_entry_expires_after_declared_window() -> None:
    result = policy().assess(
        signal(), [], current_price=105.0,
        evaluated_at=START + timedelta(hours=10),
    )

    assert result.stage is OpportunityStage.EXPIRED
    assert result.reason_code is OpportunityReason.VALIDITY_WINDOW_EXPIRED


def test_future_suffix_cannot_revise_point_in_time_assessment() -> None:
    evaluated_at = START + timedelta(hours=1, minutes=2)
    future = candle(10, high=110.0, low=89.0, close=90.0)
    first = policy().assess(
        signal(), [], current_price=102.0, evaluated_at=evaluated_at,
    )
    extended = policy().assess(
        signal(), [future], current_price=102.0, evaluated_at=evaluated_at,
    )

    assert extended == first
