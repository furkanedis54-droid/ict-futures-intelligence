from datetime import datetime, timedelta, timezone
from decimal import Decimal

from core.domain import Candlestick
from scripts.run_exp0042_oos_replay import (
    Execution,
    FundingEvent,
    ReplayPlan,
    build_report,
    cluster_bootstrap,
    effective_sample_size,
    execute_next_open,
    funding_cashflow,
    match_no_fvg_controls,
    net_r,
    raw_exit,
)


T0 = datetime(2026, 4, 6, tzinfo=timezone.utc)


def candle(hour, open_, high, low, close):
    event = T0 + timedelta(hours=hour)
    return Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        open_, high, low, close, 1,
    )


def plan(**changes):
    values = dict(
        opportunity_id="PRIMARY:BTC:1",
        symbol="BTCUSDT",
        side="BUY",
        confirmation_at=T0,
        entry_reference=Decimal("100"),
        stop_loss=Decimal("90"),
        take_profit=Decimal("120"),
    )
    values.update(changes)
    return ReplayPlan(**values)


def test_next_open_is_contiguous_and_gap_and_rr_vetoes_are_fail_closed():
    missing, missing_reason = execute_next_open(
        plan(), (candle(1, 100, 101, 99, 100),), slippage=Decimal("0.0002")
    )
    missed, missed_reason = execute_next_open(
        plan(), (candle(0, 121, 122, 119, 120),), slippage=Decimal("0.0002")
    )
    vetoed, veto_reason = execute_next_open(
        plan(take_profit=Decimal("114")),
        (candle(0, 100, 101, 99, 100),),
        slippage=Decimal("0.0002"),
    )
    assert missing is None and missing_reason == "DATA_UNAVAILABLE"
    assert missed is None and missed_reason == "MISSED_NOT_EXECUTED"
    assert vetoed is None and veto_reason == "EXECUTION_RR_VETO"


def test_stop_first_adverse_gap_and_target_has_no_improvement():
    execution = Execution(T0, Decimal("100"), Decimal("100.02"))
    both = raw_exit(plan(), execution, (candle(0, 88, 125, 85, 110),))
    target_gap = raw_exit(plan(), execution, (candle(0, 125, 126, 119, 124),))
    assert both is not None and both.reason == "STOP" and both.price == Decimal("88")
    assert target_gap is not None and target_gap.reason == "TARGET"
    assert target_gap.price == Decimal("120")


def test_time_exit_requires_exactly_contiguous_720_hour_path():
    execution = Execution(T0, Decimal("100"), Decimal("100.02"))
    short = tuple(candle(i, 100, 101, 99, 100) for i in range(719))
    complete = short + (candle(719, 100, 101, 99, 105),)
    broken = complete[:300] + complete[301:]
    assert raw_exit(plan(), execution, short) is None
    assert raw_exit(plan(), execution, broken) is None
    result = raw_exit(plan(), execution, complete)
    assert result is not None and result.reason == "TIME"
    assert result.price == Decimal("105")


def test_funding_window_sign_and_three_cost_levels_are_adverse():
    execution = Execution(T0, Decimal("100"), Decimal("100.02"))
    exit_ = raw_exit(plan(), execution, (candle(0, 100, 121, 99, 120),))
    assert exit_ is not None
    events = (
        FundingEvent(T0, Decimal("0.01"), Decimal("100")),
        FundingEvent(T0 + timedelta(minutes=30), Decimal("0.001"), Decimal("100")),
        FundingEvent(T0 + timedelta(hours=2), Decimal("0.01"), Decimal("100")),
    )
    assert funding_cashflow("BUY", T0, exit_.available_at, events, 1) == Decimal("-0.100")
    stressed = [
        net_r(
            plan(), execution, exit_, events, multiplier=value,
            commission=Decimal("0.0004"), slippage=Decimal("0.0002"),
        )
        for value in (1, 2, 3)
    ]
    assert stressed[0] > stressed[1] > stressed[2]


def test_week_cluster_bootstrap_and_effective_n_are_deterministic_and_bounded():
    records = [
        {"entry_at": (T0 + timedelta(days=7 * i)).isoformat(), "net_r_2x": value}
        for i, value in enumerate((1.0, -0.2, 0.8, 0.4))
    ]
    assert cluster_bootstrap(records, replicates=100, seed=42042) == cluster_bootstrap(records, replicates=100, seed=42042)
    value = effective_sample_size([1.0, 0.5, -0.2, 0.3])
    assert 1 <= value <= 4


def test_no_fvg_matching_is_strictly_past_same_quarter_and_without_replacement():
    primary = [
        plan(opportunity_id="p1", confirmation_at=T0 + timedelta(days=20)),
        plan(opportunity_id="p2", confirmation_at=T0 + timedelta(days=21)),
    ]
    pool = [
        plan(opportunity_id="old", confirmation_at=T0 + timedelta(days=10)),
        plan(opportunity_id="near", confirmation_at=T0 + timedelta(days=19)),
        plan(opportunity_id="future", confirmation_at=T0 + timedelta(days=22)),
        plan(opportunity_id="wrong-side", side="SELL", confirmation_at=T0 + timedelta(days=18)),
    ]
    matched = match_no_fvg_controls(primary, pool)
    assert [item.opportunity_id for item in matched] == ["near", "old"]


def test_held_out_loader_is_never_called_when_development_fails():
    calls = []

    def loader(symbols, start):
        calls.append((tuple(symbols), start))
        losing = [
            {
                "opportunity_id": f"id-{index}",
                "symbol": f"S{index % 4}",
                "entry_at": (T0 + timedelta(hours=index)).isoformat(),
                "exit_reason": "STOP",
                "net_r_1x": -1.0,
                "net_r_2x": -1.1,
                "net_r_3x": -1.2,
            }
            for index in range(30)
        ]
        return {
            "PRIMARY": losing,
            "STALE_SECOND_TOUCH": [],
            "NO_DAILY_FVG": [],
        }, {
            "PRIMARY": {},
            "STALE_SECOND_TOUCH": {},
            "NO_DAILY_FVG": {},
        }

    report = build_report(partition_loader=loader)
    assert len(calls) == 1
    assert report["decision"] == "REJECT"
    assert report["held_out_accessed"] is False
    assert report["held_out_confirmation"] is None


def test_insufficient_development_is_inconclusive_not_zero_return():
    def loader(symbols, start):
        return {"PRIMARY": [], "STALE_SECOND_TOUCH": [], "NO_DAILY_FVG": []}, {
            "PRIMARY": {"DATA_UNAVAILABLE": 3},
            "STALE_SECOND_TOUCH": {},
            "NO_DAILY_FVG": {},
        }

    report = build_report(partition_loader=loader)
    assert report["decision"] == "INCONCLUSIVE"
    assert report["development_oos"]["primary_summary"]["trade_count"] == 0
    assert report["development_oos"]["exclusions"]["PRIMARY"]["DATA_UNAVAILABLE"] == 3
