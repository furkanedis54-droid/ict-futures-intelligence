from datetime import datetime, timedelta, timezone

from core.domain import (
    Candlestick,
    EntryPolicy,
    FVGType,
    FairValueGap,
    MarketTrend,
    SignalSide,
    StructureBreak,
    StructureBreakType,
    SwingPoint,
    SwingType,
    TradeSignal,
)
from scripts.run_exp0040_blind_feasibility import (
    _body_and_extension,
    _gap_untouched_at,
    _lifecycle,
)


UTC = timezone.utc
T0 = datetime(2025, 1, 1, tzinfo=UTC)


def candle(hours, *, timeframe="1h", open_=100, high=102, low=98, close=101):
    duration = timedelta(days=1) if timeframe == "1d" else timedelta(hours=int(timeframe[:-1]))
    event = T0 + timedelta(hours=hours)
    return Candlestick("BTCUSDT", timeframe, event, event + duration, open_, high, low, close, 1.0)


def breakout():
    source = SwingPoint(
        "BTCUSDT", "4h", SwingType.SWING_HIGH, 100.0, T0, T0 + timedelta(hours=12), 0
    )
    bar = candle(12, timeframe="4h", open_=99, high=111, low=98, close=110)
    return StructureBreak(
        "BTCUSDT", "4h", StructureBreakType.BOS, MarketTrend.BULLISH,
        source, bar, bar.event_time, bar.available_at,
    )


def signal():
    trigger = candle(15, open_=105, high=110, low=100, close=108)
    return TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY, 105.0, 98.0, 119.0, 2.0,
        trigger, trigger.available_at, "HTF_BREAKOUT_RETEST_CONTINUATION",
        EntryPolicy.PROXIMAL_EDGE, htf_trend_aligned=True,
    )


def test_body_and_extension_are_measured_on_closed_breakout_bar():
    body, extension = _body_and_extension(breakout())
    assert body == 11 / 13
    assert extension == 10 / 13


def test_gap_state_uses_only_bars_available_by_cutoff():
    gap = FairValueGap(
        "BTCUSDT", "1h", FVGType.BULLISH, 105.0, 103.0, T0 + timedelta(hours=10)
    )
    stream = [
        candle(10, low=106),
        candle(11, low=105),
        candle(12, low=90),
    ]
    assert _gap_untouched_at(gap, stream, T0 + timedelta(hours=11)) is True
    assert _gap_untouched_at(gap, stream, T0 + timedelta(hours=12)) is False


def test_stop_has_pessimistic_precedence_over_same_time_acceptance_loss_and_rejection():
    plan = signal()
    rejection_and_stop = candle(16, open_=100, high=108, low=97, close=107)
    close_back = candle(13, timeframe="4h", open_=110, high=111, low=95, close=99)
    status, decided_at = _lifecycle(plan, [rejection_and_stop], [close_back], breakout(), 24)
    assert status == "STRUCTURALLY_INVALIDATED"
    assert decided_at == rejection_and_stop.available_at


def test_acceptance_loss_precedes_same_time_entry_confirmation_when_stop_is_safe():
    plan = signal()
    rejection = candle(16, open_=104, high=108, low=104, close=107)
    close_back = candle(13, timeframe="4h", open_=110, high=111, low=99, close=99)
    status, decided_at = _lifecycle(plan, [rejection], [close_back], breakout(), 24)
    assert status == "ACCEPTANCE_LOST"
    assert decided_at == close_back.available_at
