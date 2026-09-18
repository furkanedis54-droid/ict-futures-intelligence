from datetime import datetime, timedelta, timezone
from decimal import Decimal

from core.domain import Candlestick, SignalSide, TradeSignal
from risk import StructuralStopGuard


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
