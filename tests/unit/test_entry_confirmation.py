from datetime import datetime, timedelta, timezone

from core.domain import (
    Candlestick,
    EntryConfirmationStatus,
    EntryPolicy,
    SignalSide,
    TradeSignal,
)
from engine.strategy import RetraceRejectionConfirmer


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(index, open_price, high, low, close):
    event = START + timedelta(hours=index)
    return Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        open_price, high, low, close, 1.0,
    )


def signal():
    trigger = candle(0, 105.0, 110.0, 104.0, 108.0)
    return TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        100.0, 90.0, 130.0, 3.0,
        trigger, trigger.available_at,
    )


def test_retrace_rejection_creates_market_confirmation_at_closed_price() -> None:
    result = RetraceRejectionConfirmer().confirm(
        signal(),
        [candle(1, 99.0, 106.0, 98.0, 104.0)],
    )

    assert result.status is EntryConfirmationStatus.CONFIRMED
    assert result.confirmed_signal.entry_price == 104.0
    assert result.confirmed_signal.entry_policy is EntryPolicy.MARKET_CONFIRMATION
    assert result.confirmed_signal.created_at == START + timedelta(hours=2)


def test_structural_invalidation_precedes_same_bar_rejection() -> None:
    result = RetraceRejectionConfirmer().confirm(
        signal(),
        [candle(1, 89.0, 106.0, 88.0, 104.0)],
    )

    assert result.status is EntryConfirmationStatus.STRUCTURALLY_INVALIDATED
    assert result.confirmed_signal is None


def test_touch_without_bullish_close_is_not_market_confirmation() -> None:
    result = RetraceRejectionConfirmer().confirm(
        signal(),
        [candle(1, 104.0, 105.0, 99.0, 101.0)],
    )

    assert result.status is EntryConfirmationStatus.TOUCHED_WITHOUT_REJECTION


def test_future_suffix_cannot_change_an_already_available_confirmation() -> None:
    confirmer = RetraceRejectionConfirmer()
    prefix = [candle(1, 99.0, 106.0, 98.0, 104.0)]

    first = confirmer.confirm(signal(), prefix)
    with_future_loss = confirmer.confirm(
        signal(), prefix + [candle(2, 104.0, 105.0, 88.0, 89.0)]
    )

    assert first == with_future_loss


def test_confirmation_is_rejected_when_closed_price_consumes_required_rr() -> None:
    result = RetraceRejectionConfirmer().confirm(
        signal(),
        [candle(1, 99.0, 121.0, 98.0, 120.0)],
    )

    assert result.status is EntryConfirmationStatus.CONFIRMATION_RR_BELOW_MINIMUM
    assert result.confirmed_signal is None


def test_live_prefix_remains_pending_before_expiry() -> None:
    result = RetraceRejectionConfirmer().confirm(
        signal(),
        [],
        evaluated_at=START + timedelta(hours=2),
    )

    assert result.status is EntryConfirmationStatus.PENDING_UNTOUCHED
    assert result.decision_time == START + timedelta(hours=2)
