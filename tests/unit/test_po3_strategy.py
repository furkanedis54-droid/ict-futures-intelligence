from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    AlphaQualityPolicy,
    Candlestick,
    EntryPolicy,
    FVGType,
    FairValueGap,
    LiquiditySweep,
    MarketTrend,
    OBType,
    OrderBlock,
    SignalSide,
    SignalStatus,
    StructureBreak,
    StructureBreakType,
    SweepType,
    SwingPoint,
    SwingType,
)
from engine.strategy import PO3StrategyEngine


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


def swing(
    swing_type: SwingType,
    price: float,
    *,
    event_index: int = 0,
    confirmation_index: int = 1,
) -> SwingPoint:
    return SwingPoint(
        symbol="BTCUSDT",
        timeframe="1h",
        swing_type=swing_type,
        price=price,
        event_time=START + timedelta(hours=event_index),
        confirmed_at=START + timedelta(hours=confirmation_index),
        bar_index=event_index,
    )


def liquidity_sweep(
    sweeping_candle: Candlestick,
    sweep_type: SweepType,
    level: float,
) -> LiquiditySweep:
    target_type = (
        SwingType.SWING_LOW
        if sweep_type is SweepType.SSL_SWEEP
        else SwingType.SWING_HIGH
    )
    return LiquiditySweep(
        symbol="BTCUSDT",
        timeframe="1h",
        sweep_type=sweep_type,
        swept_level_price=level,
        sweeping_candle=sweeping_candle,
        associated_swing=swing(target_type, level),
        event_time=sweeping_candle.event_time,
        confirmed_at=sweeping_candle.available_at,
    )


def mss(
    breaking_candle: Candlestick,
    direction: MarketTrend,
    level: float,
) -> StructureBreak:
    swing_type = (
        SwingType.SWING_HIGH
        if direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    return StructureBreak(
        symbol="BTCUSDT",
        timeframe="1h",
        break_type=StructureBreakType.MSS,
        direction=direction,
        broken_swing=swing(swing_type, level),
        breaking_candle=breaking_candle,
        event_time=breaking_candle.event_time,
        confirmed_at=breaking_candle.available_at,
    )


def bullish_setup() -> tuple[
    list[Candlestick], LiquiditySweep, StructureBreak, FairValueGap
]:
    candles = [
        candle(0, open_price=96.0, high=99.0, low=90.0, close=94.0),
        candle(1, open_price=94.0, high=97.0, low=92.0, close=95.0),
        candle(2, open_price=94.0, high=95.0, low=89.0, close=91.0),
        candle(3, open_price=91.0, high=104.0, low=91.0, close=102.0),
        candle(4, open_price=102.0, high=122.0, low=99.0, close=120.0),
    ]
    sweep_event = liquidity_sweep(candles[2], SweepType.SSL_SWEEP, 90.0)
    shift = mss(candles[4], MarketTrend.BULLISH, 110.0)
    gap = FairValueGap(
        symbol="BTCUSDT",
        timeframe="1h",
        fvg_type=FVGType.BULLISH,
        top_price=99.0,
        bottom_price=95.0,
        created_at=candles[4].available_at,
    )
    return candles, sweep_event, shift, gap


def bearish_setup() -> tuple[
    list[Candlestick], LiquiditySweep, StructureBreak, OrderBlock
]:
    candles = [
        candle(0, open_price=124.0, high=130.0, low=121.0, close=126.0),
        candle(1, open_price=126.0, high=129.0, low=123.0, close=125.0),
        candle(2, open_price=125.0, high=131.0, low=124.0, close=129.0),
        candle(3, open_price=129.0, high=130.0, low=114.0, close=116.0),
        candle(4, open_price=116.0, high=121.0, low=98.0, close=100.0),
    ]
    sweep_event = liquidity_sweep(candles[2], SweepType.BSL_SWEEP, 130.0)
    shift = mss(candles[4], MarketTrend.BEARISH, 110.0)
    block = OrderBlock(
        symbol="BTCUSDT",
        timeframe="1h",
        ob_type=OBType.BEARISH,
        high_price=candles[2].high,
        low_price=candles[2].low,
        candle=candles[2],
        triggering_break=shift,
        created_at=shift.confirmed_at,
    )
    return candles, sweep_event, shift, block


def test_generates_bullish_po3_signal_from_closed_confluence() -> None:
    candles, sweep_event, shift, gap = bullish_setup()

    signals = PO3StrategyEngine().generate_signals(
        candles, [sweep_event], [shift], [gap], []
    )

    assert len(signals) == 1
    assert signals[0].side is SignalSide.BUY
    assert signals[0].entry_price == gap.top_price
    assert signals[0].stop_loss == sweep_event.sweeping_candle.low
    assert signals[0].take_profit == shift.breaking_candle.close
    assert signals[0].risk_reward_ratio == pytest.approx(2.1)
    assert signals[0].created_at == shift.confirmed_at
    assert signals[0].trigger_candle is candles[4]
    assert signals[0].status is SignalStatus.PENDING


def test_generates_bearish_po3_signal_with_active_order_block() -> None:
    candles, sweep_event, shift, block = bearish_setup()

    signals = PO3StrategyEngine().generate_signals(
        candles, [sweep_event], [shift], [], [block]
    )

    assert len(signals) == 1
    assert signals[0].side is SignalSide.SELL
    assert signals[0].entry_price == block.low_price
    assert signals[0].stop_loss == sweep_event.sweeping_candle.high
    assert signals[0].take_profit == shift.breaking_candle.close
    assert signals[0].risk_reward_ratio == pytest.approx(24.0 / 7.0)


def test_consequent_encroachment_uses_causal_poi_midpoint() -> None:
    candles, sweep_event, shift, gap = bullish_setup()

    signal = PO3StrategyEngine(
        entry_policy=EntryPolicy.CONSEQUENT_ENCROACHMENT
    ).generate_signals(candles, [sweep_event], [shift], [gap], [])[0]

    assert signal.entry_price == pytest.approx(97.0)
    assert signal.entry_policy is EntryPolicy.CONSEQUENT_ENCROACHMENT
    assert signal.stop_loss == sweep_event.sweeping_candle.low
    assert signal.take_profit == shift.breaking_candle.close


def test_strong_reclaim_policy_rejects_marginal_sweep_close() -> None:
    candles, _, shift, gap = bullish_setup()
    weak_sweep_candle = candle(
        2, open_price=94.0, high=95.0, low=89.0, close=90.1
    )
    candles[2] = weak_sweep_candle
    weak_sweep = liquidity_sweep(
        weak_sweep_candle, SweepType.SSL_SWEEP, 90.0
    )
    engine = PO3StrategyEngine(
        alpha_quality_policy=AlphaQualityPolicy(
            require_strong_sweep_reclaim=True,
            policy_version="test-reclaim-v1",
        )
    )

    signals = engine.generate_signals(
        candles, [weak_sweep], [shift], [gap], []
    )

    assert signals == []
    assert engine.last_alpha_rejections[0].reason_code == (
        "SWEEP_RECLAIM_BELOW_MINIMUM"
    )
    assert engine.last_alpha_rejections[0].observed_value == pytest.approx(0.1)


def test_mss_displacement_policy_rejects_small_body_break() -> None:
    candles, sweep_event, _, _ = bullish_setup()
    weak_break_candle = candle(
        4, open_price=119.0, high=122.0, low=99.0, close=120.0
    )
    candles[4] = weak_break_candle
    weak_shift = mss(weak_break_candle, MarketTrend.BULLISH, 110.0)
    gap = FairValueGap(
        symbol="BTCUSDT",
        timeframe="1h",
        fvg_type=FVGType.BULLISH,
        top_price=99.0,
        bottom_price=95.0,
        created_at=weak_break_candle.available_at,
    )
    engine = PO3StrategyEngine(
        alpha_quality_policy=AlphaQualityPolicy(
            require_mss_displacement=True,
            policy_version="test-displacement-v1",
        )
    )

    signals = engine.generate_signals(
        candles, [sweep_event], [weak_shift], [gap], []
    )

    assert signals == []
    assert engine.last_alpha_rejections[0].reason_code == (
        "MSS_BODY_FRACTION_BELOW_MINIMUM"
    )


def test_missing_mss_does_not_generate_signal() -> None:
    candles, sweep_event, _, gap = bullish_setup()

    signals = PO3StrategyEngine().generate_signals(
        candles, [sweep_event], [], [gap], []
    )

    assert signals == []


def test_below_minimum_risk_reward_is_rejected() -> None:
    candles, sweep_event, shift, gap = bullish_setup()

    signals = PO3StrategyEngine().generate_signals(
        candles, [sweep_event], [shift], [gap], [], min_rr=2.2
    )

    assert signals == []


def test_minimum_risk_reward_cannot_be_configured_below_safety_floor() -> None:
    with pytest.raises(ValueError, match="at least 1.5"):
        PO3StrategyEngine(min_rr=1.49)


def test_as_of_prevents_future_confluence_from_creating_past_signal() -> None:
    candles, sweep_event, shift, gap = bullish_setup()
    engine = PO3StrategyEngine()

    before_confirmation = engine.generate_signals(
        candles,
        [sweep_event],
        [shift],
        [gap],
        [],
        as_of=START + timedelta(hours=4),
    )
    at_confirmation = engine.generate_signals(
        candles,
        [sweep_event],
        [shift],
        [gap],
        [],
        as_of=START + timedelta(hours=5),
    )

    assert before_confirmation == []
    assert len(at_confirmation) == 1
    assert at_confirmation[0].created_at == START + timedelta(hours=5)


def test_trade_signal_is_immutable() -> None:
    candles, sweep_event, shift, gap = bullish_setup()
    signal = PO3StrategyEngine().generate_signals(
        candles, [sweep_event], [shift], [gap], []
    )[0]

    with pytest.raises(FrozenInstanceError):
        signal.status = SignalStatus.TRIGGERED  # type: ignore[misc]
