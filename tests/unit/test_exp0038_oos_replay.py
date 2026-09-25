from datetime import datetime, timedelta, timezone
from decimal import Decimal

from scripts.run_exp0038_blind_annotation import MinuteBar
from scripts.run_exp0038_oos_replay import (
    FundingEvent,
    ReplayPlan,
    deduplicate_opportunity_plans,
    effective_sample_size,
    holm_adjust,
    net_r,
    raw_exit,
)


BASE = datetime(2026, 6, 1, tzinfo=timezone.utc)


def bar(index, open_, high, low, close):
    event = BASE + timedelta(minutes=index)
    return MinuteBar(event, event + timedelta(minutes=1), *(Decimal(str(v)) for v in (open_, high, low, close, 10)))


def plan(**changes):
    values = dict(
        opportunity_id="BTCUSDT:2026-06-01:LOW",
        symbol="BTCUSDT",
        direction="BULLISH",
        route="WICK_REJECTION_5M",
        location_family="FVG",
        location_timeframe="5m",
        location_created_at=BASE - timedelta(hours=1),
        reference_entry_at=BASE,
        reference_entry=Decimal("100"),
        invalidation=Decimal("90"),
        window_end=BASE + timedelta(minutes=4),
    )
    values.update(changes)
    return ReplayPlan(**values)


def test_same_bar_stop_and_target_is_pessimistically_stop_first() -> None:
    exit_ = raw_exit(plan(), (bar(0, 100, 121, 89, 110),), Decimal("2"))

    assert exit_.reason == "STOP"
    assert exit_.price == Decimal("90")


def test_gap_through_stop_and_cost_stress_are_adverse() -> None:
    item = plan()
    exit_ = raw_exit(item, (bar(0, 88, 91, 85, 89),), Decimal("2"))
    funding = (FundingEvent(BASE + timedelta(seconds=30), Decimal("0.001"), Decimal("100")),)
    values = [
        net_r(item, exit_, funding, multiplier=m, commission=Decimal("0.0004"), slippage=Decimal("0.0002"))
        for m in (1, 2, 3)
    ]

    assert exit_.price == Decimal("88")
    assert values[0] > values[1] > values[2]


def test_dedup_prefers_fvg_and_union_prefers_frozen_route_on_tie() -> None:
    ob = plan(location_family="ORDER_BLOCK")
    fvg = plan(location_family="FVG")
    choch = plan(route="CHOCH_5M", location_family="ORDER_BLOCK")
    selected = deduplicate_opportunity_plans(
        (ob, fvg, choch),
        ("CHOCH_5M", "WICK_REJECTION_5M", "WICK_REJECTION_15M", "CHOCH_1M_LEGACY"),
    )

    wick = next(item for item in selected if item.route == "WICK_REJECTION_5M")
    union = next(item for item in selected if item.route == "CONTROLLED_UNION")
    assert wick.location_family == "FVG"
    assert union.location_family == "ORDER_BLOCK"


def test_holm_adjustment_and_effective_n_are_deterministic() -> None:
    adjusted = holm_adjust({"a": 0.01, "b": 0.03, "c": 0.2})

    assert adjusted == {"a": 0.03, "b": 0.06, "c": 0.2}
    assert 1 <= effective_sample_size([1.0, -1.0, 1.0, -1.0]) <= 4
