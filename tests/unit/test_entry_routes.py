from datetime import datetime, timedelta, timezone

from core.domain import (
    Candlestick,
    EntryRoute,
    EntryRouteStatus,
    FVGType,
    FairValueGap,
    SignalSide,
    TradeSignal,
)
from engine.strategy import EntryRouteConfirmer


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
        100.0, 90.0, 160.0, 6.0,
        trigger, trigger.available_at,
    )


def bearish_gap(created_at):
    return FairValueGap(
        symbol="BTCUSDT",
        timeframe="1h",
        fvg_type=FVGType.BEARISH,
        top_price=110.0,
        bottom_price=105.0,
        created_at=created_at,
    )


def test_csd_requires_a_later_close_through_counter_delivery_open() -> None:
    touch_and_reference = candle(1, 104.0, 105.0, 99.0, 101.0)
    delivery_flip = candle(2, 101.0, 107.0, 100.0, 105.0)

    result = EntryRouteConfirmer().confirm(
        signal(), [touch_and_reference, delivery_flip], [], EntryRoute.CSD
    )

    assert result.status is EntryRouteStatus.CONFIRMED
    assert result.confirmed_signal.entry_price == 105.0
    assert result.decision_time == delivery_flip.available_at


def test_structural_stop_precedes_same_bar_csd() -> None:
    result = EntryRouteConfirmer().confirm(
        signal(),
        [
            candle(1, 104.0, 105.0, 99.0, 101.0),
            candle(2, 101.0, 107.0, 89.0, 105.0),
        ],
        [],
        EntryRoute.CSD,
    )

    assert result.status is EntryRouteStatus.STRUCTURALLY_INVALIDATED
    assert result.confirmed_signal is None


def test_ifvg_requires_opposite_gap_inversion_then_a_later_retest() -> None:
    gap = bearish_gap(START + timedelta(hours=2))
    inversion = candle(2, 106.0, 112.0, 104.0, 111.0)
    retest = candle(3, 108.0, 113.0, 107.0, 112.0)

    inversion_only = EntryRouteConfirmer().confirm(
        signal(), [inversion], [gap], EntryRoute.IFVG,
        evaluated_at=inversion.available_at,
    )
    confirmed = EntryRouteConfirmer().confirm(
        signal(), [inversion, retest], [gap], EntryRoute.IFVG
    )

    assert inversion_only.status is EntryRouteStatus.PENDING
    assert confirmed.status is EntryRouteStatus.CONFIRMED
    assert confirmed.decision_time == retest.available_at


def test_same_candle_cannot_both_invert_and_retest_ifvg() -> None:
    gap = bearish_gap(START + timedelta(hours=2))
    inversion = candle(2, 106.0, 112.0, 104.0, 111.0)

    result = EntryRouteConfirmer().confirm(
        signal(), [inversion], [gap], EntryRoute.IFVG
    )

    assert result.status is EntryRouteStatus.INVERTED_WITHOUT_RETEST


def test_controlled_union_uses_fixed_attribution_for_same_time_routes() -> None:
    reference = candle(1, 104.0, 105.0, 99.0, 101.0)
    shared_confirmation = candle(2, 101.0, 107.0, 100.0, 105.0)

    result = EntryRouteConfirmer().confirm(
        signal(),
        [reference, shared_confirmation],
        [],
        EntryRoute.CONTROLLED_UNION,
    )

    assert result.status is EntryRouteStatus.CONFIRMED
    assert result.satisfied_routes == (EntryRoute.H1_REJECTION, EntryRoute.CSD)
    assert result.confirmed_signal.setup_type.endswith("CONTROLLED_UNION")


def test_future_suffix_cannot_revise_an_available_route_confirmation() -> None:
    prefix = [
        candle(1, 104.0, 105.0, 99.0, 101.0),
        candle(2, 101.0, 107.0, 100.0, 105.0),
    ]
    confirmer = EntryRouteConfirmer()

    first = confirmer.confirm(signal(), prefix, [], EntryRoute.CSD)
    later = confirmer.confirm(
        signal(), prefix + [candle(3, 105.0, 106.0, 89.0, 91.0)], [], EntryRoute.CSD
    )

    assert first == later
