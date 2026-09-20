from datetime import datetime, timedelta, timezone

from core.domain import (
    Candlestick,
    MarketTrend,
    Order,
    PendingOrderLifecyclePolicy,
    SignalSide,
    StructureBreak,
    StructureBreakType,
    StructuralFreshnessPolicy,
    SwingPoint,
    SwingType,
    TradeSignal,
)


START = datetime(2026, 9, 18, tzinfo=timezone.utc)


def order() -> Order:
    return Order(
        order_id="order-1",
        signal_id="signal-1",
        symbol="BTCUSDT",
        side=SignalSide.BUY,
        price=100.0,
        stop_loss=90.0,
        take_profit=120.0,
        created_at=START,
    )


def test_unlimited_policy_never_expires_pending_order() -> None:
    policy = PendingOrderLifecyclePolicy(None, timedelta(minutes=15), "unlimited-v1")

    assert policy.evaluate(order(), START + timedelta(days=30)) is None


def test_ttl_is_inclusive_at_final_eligible_bar_close() -> None:
    policy = PendingOrderLifecyclePolicy(4, timedelta(minutes=15), "ttl-4-v1")

    assert policy.evaluate(order(), START + timedelta(minutes=60)) is None


def test_ttl_expiry_is_attributed_after_final_eligible_bar() -> None:
    policy = PendingOrderLifecyclePolicy(4, timedelta(minutes=15), "ttl-4-v1")

    expiry = policy.evaluate(order(), START + timedelta(minutes=75))

    assert expiry is not None
    assert expiry.expires_at == START + timedelta(minutes=60)
    assert expiry.evaluated_at == START + timedelta(minutes=75)
    assert expiry.reason_code == "MAX_PENDING_AGE_EXCEEDED"


def mss(direction: MarketTrend, confirmed_at: datetime) -> StructureBreak:
    bullish = direction is MarketTrend.BULLISH
    swing = SwingPoint(
        symbol="BTCUSDT",
        timeframe="15m",
        swing_type=SwingType.SWING_HIGH if bullish else SwingType.SWING_LOW,
        price=105.0 if bullish else 95.0,
        event_time=START - timedelta(minutes=45),
        confirmed_at=START - timedelta(minutes=15),
        bar_index=0,
    )
    breaking = Candlestick(
        symbol="BTCUSDT",
        timeframe="15m",
        event_time=confirmed_at - timedelta(minutes=15),
        available_at=confirmed_at,
        open=100.0,
        high=107.0,
        low=93.0,
        close=106.0 if bullish else 94.0,
        volume=10.0,
    )
    return StructureBreak(
        symbol="BTCUSDT",
        timeframe="15m",
        break_type=StructureBreakType.MSS,
        direction=direction,
        broken_swing=swing,
        breaking_candle=breaking,
        event_time=breaking.event_time,
        confirmed_at=confirmed_at,
    )


def test_opposing_mss_invalidates_only_after_close_confirmation() -> None:
    policy = StructuralFreshnessPolicy(True, False, "opposing-mss-v1")
    event = mss(MarketTrend.BEARISH, START + timedelta(minutes=15))

    assert policy.opposing_mss(
        order(), [event], as_of=event.confirmed_at
    ) is None
    decision = policy.opposing_mss(
        order(), [event], as_of=START + timedelta(minutes=30)
    )

    assert decision is not None
    assert decision.reason_code == "OPPOSING_MSS_CONFIRMED"
    assert decision.invalidated_at == event.confirmed_at


def test_newer_same_side_signal_supersedes_older_pending_order() -> None:
    policy = StructuralFreshnessPolicy(False, True, "supersession-v1")
    trigger = Candlestick(
        symbol="BTCUSDT",
        timeframe="15m",
        event_time=START,
        available_at=START + timedelta(minutes=15),
        open=105.0,
        high=110.0,
        low=101.0,
        close=108.0,
        volume=10.0,
    )
    newer = TradeSignal(
        symbol="BTCUSDT",
        timeframe="15m",
        side=SignalSide.BUY,
        entry_price=100.0,
        stop_loss=90.0,
        take_profit=120.0,
        risk_reward_ratio=2.0,
        trigger_candle=trigger,
        created_at=trigger.available_at,
    )

    decision = policy.newer_same_side_signal(order(), newer)

    assert decision is not None
    assert decision.reason_code == "NEWER_SAME_SIDE_SIGNAL"
