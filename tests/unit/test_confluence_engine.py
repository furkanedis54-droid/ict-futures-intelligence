from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    FVGType,
    FairValueGap,
    SignalSide,
    SwingPoint,
    SwingType,
    TradeSignal,
)
from engine.strategy import MultiTimeframeConfluenceEngine


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


def htf_candle(index: int, close: float = 105.0) -> Candlestick:
    event_time = START + timedelta(hours=index * 4)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="4h",
        event_time=event_time,
        available_at=event_time + timedelta(hours=4),
        open=close - 1.0,
        high=close + 2.0,
        low=close - 2.0,
        close=close,
        volume=400.0,
    )


def ltf_signal(side: SignalSide) -> TradeSignal:
    trigger = Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=START + timedelta(hours=15),
        available_at=START + timedelta(hours=16),
        open=104.0,
        high=108.0,
        low=103.0,
        close=107.0,
        volume=100.0,
    )
    if side is SignalSide.BUY:
        entry, stop, target = 105.0, 95.0, 125.0
    else:
        entry, stop, target = 105.0, 115.0, 85.0
    return TradeSignal(
        symbol="BTCUSDT",
        timeframe="1h",
        side=side,
        entry_price=entry,
        stop_loss=stop,
        take_profit=target,
        risk_reward_ratio=2.0,
        trigger_candle=trigger,
        created_at=trigger.available_at,
    )


def htf_swing(
    swing_type: SwingType,
    price: float,
    *,
    event_hour: int,
    confirmed_hour: int,
    bar_index: int,
) -> SwingPoint:
    return SwingPoint(
        symbol="BTCUSDT",
        timeframe="4h",
        swing_type=swing_type,
        price=price,
        event_time=START + timedelta(hours=event_hour),
        confirmed_at=START + timedelta(hours=confirmed_hour),
        bar_index=bar_index,
    )


def bullish_htf_swings() -> list[SwingPoint]:
    return [
        htf_swing(
            SwingType.SWING_HIGH,
            110.0,
            event_hour=0,
            confirmed_hour=8,
            bar_index=0,
        ),
        htf_swing(
            SwingType.SWING_LOW,
            90.0,
            event_hour=0,
            confirmed_hour=8,
            bar_index=0,
        ),
        htf_swing(
            SwingType.SWING_LOW,
            100.0,
            event_hour=4,
            confirmed_hour=12,
            bar_index=1,
        ),
        htf_swing(
            SwingType.SWING_HIGH,
            120.0,
            event_hour=8,
            confirmed_hour=16,
            bar_index=2,
        ),
    ]


def aligned_fvg() -> FairValueGap:
    return FairValueGap(
        symbol="BTCUSDT",
        timeframe="4h",
        fvg_type=FVGType.BULLISH,
        top_price=106.0,
        bottom_price=104.0,
        created_at=START + timedelta(hours=12),
    )


def test_signal_opposing_closed_htf_trend_is_filtered() -> None:
    candles = [htf_candle(index) for index in range(4)]
    sell_signal = ltf_signal(SignalSide.SELL)

    result = MultiTimeframeConfluenceEngine().filter_and_score_signals(
        [sell_signal], candles, bullish_htf_swings(), [], []
    )

    assert result == []


def test_aligned_htf_key_zone_increases_confluence_score() -> None:
    candles = [htf_candle(index) for index in range(4)]
    signal = ltf_signal(SignalSide.BUY)
    engine = MultiTimeframeConfluenceEngine()

    without_zone = engine.filter_and_score_signals(
        [signal], candles, bullish_htf_swings(), [], []
    )[0]
    with_zone = engine.filter_and_score_signals(
        [signal], candles, bullish_htf_swings(), [aligned_fvg()], []
    )[0]

    assert without_zone.htf_trend_aligned is True
    assert without_zone.htf_key_zone_aligned is False
    assert with_zone.htf_key_zone_aligned is True
    assert with_zone.confluence_score > without_zone.confluence_score
    assert with_zone.confluence_score - without_zone.confluence_score == pytest.approx(0.3)


def test_required_htf_key_zone_filters_signal_outside_zone() -> None:
    candles = [htf_candle(index) for index in range(4)]
    signal = ltf_signal(SignalSide.BUY)
    engine = MultiTimeframeConfluenceEngine()

    rejected = engine.filter_and_score_signals(
        [signal],
        candles,
        bullish_htf_swings(),
        [],
        [],
        require_htf_key_zone_alignment=True,
    )
    accepted = engine.filter_and_score_signals(
        [signal],
        candles,
        bullish_htf_swings(),
        [aligned_fvg()],
        [],
        require_htf_key_zone_alignment=True,
    )

    assert rejected == []
    assert len(accepted) == 1
    assert accepted[0].htf_key_zone_aligned is True


def test_future_htf_closes_do_not_change_historical_signal_score() -> None:
    closed_at_signal = [htf_candle(index) for index in range(4)]
    future_candles = [htf_candle(4, 95.0), htf_candle(5, 85.0)]
    future_bearish_swings = [
        htf_swing(
            SwingType.SWING_HIGH,
            115.0,
            event_hour=12,
            confirmed_hour=20,
            bar_index=3,
        ),
        htf_swing(
            SwingType.SWING_LOW,
            95.0,
            event_hour=12,
            confirmed_hour=20,
            bar_index=3,
        ),
        htf_swing(
            SwingType.SWING_HIGH,
            105.0,
            event_hour=16,
            confirmed_hour=24,
            bar_index=4,
        ),
        htf_swing(
            SwingType.SWING_LOW,
            85.0,
            event_hour=16,
            confirmed_hour=24,
            bar_index=4,
        ),
    ]
    signal = ltf_signal(SignalSide.BUY)
    engine = MultiTimeframeConfluenceEngine()

    truncated = engine.filter_and_score_signals(
        [signal],
        closed_at_signal,
        bullish_htf_swings(),
        [aligned_fvg()],
        [],
        as_of=signal.created_at,
    )
    full_history = engine.filter_and_score_signals(
        [signal],
        [*closed_at_signal, *future_candles],
        [*bullish_htf_swings(), *future_bearish_swings],
        [aligned_fvg()],
        [],
        as_of=START + timedelta(hours=24),
    )

    assert full_history == truncated
    assert full_history[0].htf_trend_aligned is True
