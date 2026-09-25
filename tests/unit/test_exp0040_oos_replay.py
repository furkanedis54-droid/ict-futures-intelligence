from datetime import datetime, timedelta, timezone
from decimal import Decimal

from core.domain import Candlestick
from scripts.run_exp0040_oos_replay import (
    Execution,
    FundingEvent,
    ReplayPlan,
    cluster_bootstrap,
    execute_next_open,
    funding_cashflow,
    net_r,
    raw_exit,
    build_report,
)


T0 = datetime(2026, 1, 5, tzinfo=timezone.utc)


def candle(hour, open_, high, low, close):
    event = T0 + timedelta(hours=hour)
    return Candlestick("BTCUSDT", "1h", event, event + timedelta(hours=1), open_, high, low, close, 1)


def plan(**changes):
    values = dict(
        opportunity_id="BTC:1", symbol="BTCUSDT", side="BUY",
        confirmation_at=T0, entry_reference=Decimal("100"),
        stop_loss=Decimal("90"), take_profit=Decimal("120"),
    )
    values.update(changes)
    return ReplayPlan(**values)


def test_entry_requires_next_contiguous_open_and_rejects_gap_beyond_geometry():
    missing, reason = execute_next_open(plan(), (candle(1, 100, 101, 99, 100),), slippage=Decimal("0.0002"))
    missed, missed_reason = execute_next_open(plan(), (candle(0, 121, 122, 119, 120),), slippage=Decimal("0.0002"))

    assert missing is None and reason == "DATA_UNAVAILABLE"
    assert missed is None and missed_reason == "MISSED_NOT_EXECUTED"


def test_same_bar_stop_and_target_is_stop_first_and_gap_is_adverse():
    execution, _ = execute_next_open(plan(), (candle(0, 100, 121, 89, 110),), slippage=Decimal("0.0002"))
    assert execution is not None
    exit_ = raw_exit(plan(), execution, (candle(0, 88, 121, 85, 110),))

    assert exit_ is not None
    assert exit_.reason == "STOP"
    assert exit_.price == Decimal("88")


def test_time_exit_requires_complete_720_hour_path():
    execution = Execution(T0, Decimal("100"), Decimal("100.02"))
    short = tuple(candle(i, 100, 101, 99, 100) for i in range(719))
    complete = short + (candle(719, 100, 101, 99, 105),)

    assert raw_exit(plan(), execution, short) is None
    result = raw_exit(plan(), execution, complete)
    assert result is not None and result.reason == "TIME" and result.price == Decimal("105")


def test_funding_window_sign_and_cost_stress_are_adverse():
    execution = Execution(T0, Decimal("100"), Decimal("100.02"))
    exit_ = raw_exit(plan(), execution, (candle(0, 100, 121, 99, 120),))
    assert exit_ is not None
    events = (
        FundingEvent(T0, Decimal("0.01"), Decimal("100")),
        FundingEvent(T0 + timedelta(minutes=30), Decimal("0.001"), Decimal("100")),
        FundingEvent(T0 + timedelta(hours=2), Decimal("0.01"), Decimal("100")),
    )
    assert funding_cashflow("BUY", T0, exit_.available_at, events, 1) == Decimal("-0.100")
    values = [net_r(plan(), execution, exit_, events, multiplier=m, commission=Decimal("0.0004"), slippage=Decimal("0.0002")) for m in (1, 2, 3)]
    assert values[0] > values[1] > values[2]


def test_week_cluster_bootstrap_is_seed_deterministic():
    records = [
        {"entry_at": (T0 + timedelta(days=7 * i)).isoformat(), "net_r_2x": value}
        for i, value in enumerate((1.0, -0.2, 0.8, 0.4))
    ]
    assert cluster_bootstrap(records, replicates=100, seed=40004) == cluster_bootstrap(records, replicates=100, seed=40004)


def test_held_out_partition_is_not_loaded_when_development_fails():
    calls = []

    def loader(symbols, start):
        calls.append((tuple(symbols), start))
        rows = [
            {
                "opportunity_id": f"id-{i}", "symbol": f"S{i % 4}",
                "entry_at": (T0 + timedelta(hours=i)).isoformat(),
                "exit_reason": "STOP", "net_r_1x": -1.0,
                "net_r_2x": -1.1, "net_r_3x": -1.2,
            }
            for i in range(30)
        ]
        return rows, {}

    report = build_report(partition_loader=loader)

    assert len(calls) == 1
    assert report["held_out_accessed"] is False
    assert report["held_out_confirmation"] is None
