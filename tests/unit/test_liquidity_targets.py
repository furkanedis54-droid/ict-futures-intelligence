from dataclasses import FrozenInstanceError, replace
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    ExitPolicy,
    FVGType,
    FairValueGap,
    LiquidityPool,
    LiquidityType,
    SignalSide,
    SwingPoint,
    SwingType,
    TargetType,
    TradeSignal,
)
from engine.strategy import LiquidityTargetSelector
from engine.backtest import PartialExitBacktester
from adapters.database import SQLiteTradeJournal
from adapters.live_streamer import BinanceKlineStreamer
from cli.live_runner import LiveRunner


START = datetime(2026, 9, 18, tzinfo=timezone.utc)


def swing(price: float, index: int, *, high: bool = True, timeframe: str = "15m", confirmed_offset: int = 2) -> SwingPoint:
    return SwingPoint(
        symbol="BTCUSDT",
        timeframe=timeframe,
        swing_type=SwingType.SWING_HIGH if high else SwingType.SWING_LOW,
        price=price,
        event_time=START + timedelta(minutes=index),
        confirmed_at=START + timedelta(minutes=index + confirmed_offset),
        bar_index=index,
    )


def signal() -> TradeSignal:
    created_at = START + timedelta(minutes=30)
    trigger = Candlestick(
        "BTCUSDT", "15m", START + timedelta(minutes=15), created_at,
        105.0, 121.0, 99.0, 120.0, 100.0,
    )
    return TradeSignal(
        "BTCUSDT", "15m", SignalSide.BUY, 100.0, 90.0, 120.0, 2.0,
        trigger, created_at,
    )


def external_pool() -> LiquidityPool:
    first = swing(125.0, 3)
    second = swing(125.0, 8)
    return LiquidityPool(
        symbol="BTCUSDT",
        timeframe="15m",
        pool_type=LiquidityType.EQH,
        level_price=125.0,
        swing_points=(first, second),
        created_at=second.confirmed_at,
    )


def test_variant_a_selects_internal_then_external_liquidity() -> None:
    item = signal()
    plan = LiquidityTargetSelector().select(
        item,
        swings=[swing(112.0, 5)],
        pools=[external_pool()],
        fvgs=[],
        policy=ExitPolicy.VARIANT_A,
    )

    assert plan.shadow is True
    assert [target.price for target in plan.targets] == [112.0, 125.0]
    assert [target.target_type for target in plan.targets] == [
        TargetType.INTERNAL_SWING,
        TargetType.EXTERNAL_LIQUIDITY,
    ]
    assert [target.allocation_fraction for target in plan.targets] == [0.5, 0.5]
    assert [target.expected_r for target in plan.targets] == [1.2, 2.5]


def test_baseline_scales_half_at_fixed_1_5r_then_half_at_structural_target() -> None:
    item = signal()

    plan = LiquidityTargetSelector().select(
        item,
        swings=[],
        pools=[],
        fvgs=[],
        policy=ExitPolicy.BASELINE,
    )

    assert [target.price for target in plan.targets] == [115.0, 120.0]
    assert [target.target_type for target in plan.targets] == [
        TargetType.FIXED_R_FALLBACK,
        TargetType.LEGACY_TARGET_FALLBACK,
    ]
    assert [target.allocation_fraction for target in plan.targets] == [0.5, 0.5]


def test_variant_b_adds_causal_htf_runner() -> None:
    item = signal()
    plan = LiquidityTargetSelector().select(
        item,
        swings=[swing(112.0, 5)],
        pools=[external_pool()],
        fvgs=[],
        htf_swings=[swing(140.0, 4, timeframe="1h")],
        policy=ExitPolicy.VARIANT_B,
    )

    assert [target.target_type for target in plan.targets] == [
        TargetType.INTERNAL_SWING,
        TargetType.EXTERNAL_LIQUIDITY,
        TargetType.HTF_LIQUIDITY,
    ]
    assert [target.allocation_fraction for target in plan.targets] == [0.4, 0.4, 0.2]


def test_dynamic_rr_expands_but_never_shortens_structural_target() -> None:
    item = signal()
    near_swings = (swing(118.0, 3), swing(118.0, 8))
    nearer = LiquidityPool(
        symbol="BTCUSDT",
        timeframe="15m",
        pool_type=LiquidityType.EQH,
        level_price=118.0,
        swing_points=near_swings,
        created_at=near_swings[-1].confirmed_at,
    )
    farther = external_pool()

    plan = LiquidityTargetSelector().select(
        item,
        swings=[],
        pools=[nearer, farther],
        fvgs=[],
        policy=ExitPolicy.DYNAMIC_RR_EXTERNAL,
    )

    assert [target.price for target in plan.targets] == [115.0, 125.0]
    assert plan.targets[1].target_type is TargetType.EXTERNAL_LIQUIDITY
    assert all(target.price >= item.take_profit_1 for target in plan.targets)


def test_dynamic_rr_htf_runner_must_be_beyond_expanded_target() -> None:
    item = signal()
    plan = LiquidityTargetSelector().select(
        item,
        swings=[],
        pools=[external_pool()],
        fvgs=[],
        htf_swings=[
            swing(123.0, 4, timeframe="1h"),
            swing(140.0, 5, timeframe="1h"),
        ],
        policy=ExitPolicy.DYNAMIC_RR_HTF,
    )

    assert [target.price for target in plan.targets] == [115.0, 125.0, 140.0]
    assert plan.targets[-1].target_type is TargetType.HTF_LIQUIDITY


def test_counter_fvg_is_imbalance_target_not_external_liquidity() -> None:
    item = signal()
    gap = FairValueGap(
        symbol="BTCUSDT",
        timeframe="15m",
        fvg_type=FVGType.BEARISH,
        top_price=118.0,
        bottom_price=111.0,
        created_at=START + timedelta(minutes=20),
    )

    plan = LiquidityTargetSelector().select(
        item,
        swings=[],
        pools=[external_pool()],
        fvgs=[gap],
        policy=ExitPolicy.VARIANT_A,
    )

    assert plan.targets[0].price == 111.0
    assert plan.targets[0].target_type is TargetType.COUNTER_FVG
    assert plan.targets[1].target_type is TargetType.EXTERNAL_LIQUIDITY


def test_future_evidence_is_excluded_and_plan_is_immutable() -> None:
    item = signal()
    future = swing(110.0, 29, confirmed_offset=2)
    plan = LiquidityTargetSelector().select(
        item,
        swings=[future],
        pools=[],
        fvgs=[],
        policy=ExitPolicy.VARIANT_A,
    )

    assert [target.target_type for target in plan.targets] == [
        TargetType.FIXED_R_FALLBACK,
        TargetType.LEGACY_TARGET_FALLBACK,
    ]
    assert all(target.source_available_at <= item.created_at for target in plan.targets)
    with pytest.raises(FrozenInstanceError):
        plan.shadow = False  # type: ignore[misc]


def test_custom_target_floors_require_a_distinct_policy_version() -> None:
    with pytest.raises(ValueError, match="policy_version"):
        LiquidityTargetSelector(min_internal_r=1.25)

    selector = LiquidityTargetSelector(
        min_internal_r=1.25,
        policy_version="liquidity-targets-v1-internal-1.25",
    )

    assert selector.policy_version == "liquidity-targets-v1-internal-1.25"


def test_counterfactual_signal_identity_includes_frozen_prices() -> None:
    first = signal()
    second = replace(
        first,
        entry_price=101.0,
        stop_loss=91.0,
        take_profit=121.0,
    )

    assert PartialExitBacktester.signal_id(first) != PartialExitBacktester.signal_id(second)
    assert PartialExitBacktester.signal_key(first) != PartialExitBacktester.signal_key(second)


def execution_candle(index: int, *, high: float, low: float, close: float) -> Candlestick:
    event_time = START + timedelta(minutes=30 + index * 15)
    return Candlestick(
        "BTCUSDT", "15m", event_time, event_time + timedelta(minutes=15),
        close, high, low, close, 100.0,
    )


def test_partial_exit_backtest_scales_out_and_charges_fees() -> None:
    item = signal()
    plan = LiquidityTargetSelector().select(
        item,
        swings=[swing(112.0, 5)],
        pools=[external_pool()],
        fvgs=[],
        policy=ExitPolicy.VARIANT_A,
    )
    report = PartialExitBacktester().evaluate(
        [item],
        {PartialExitBacktester.signal_key(item): plan},
        [
            execution_candle(0, high=110.0, low=99.0, close=105.0),
            execution_candle(1, high=126.0, low=95.0, close=124.0),
        ],
    )

    assert len(report.trades) == 1
    assert report.trades[0].targets_hit == (
        TargetType.INTERNAL_SWING,
        TargetType.EXTERNAL_LIQUIDITY,
    )
    assert report.expectancy_r < 1.85  # 0.5*1.2 + 0.5*2.5 before fees
    assert report.expectancy_r > 1.8


def test_partial_exit_backtest_resolves_same_bar_ambiguity_stop_first() -> None:
    item = signal()
    plan = LiquidityTargetSelector().select(
        item,
        swings=[swing(112.0, 5)],
        pools=[external_pool()],
        fvgs=[],
        policy=ExitPolicy.VARIANT_A,
    )
    report = PartialExitBacktester().evaluate(
        [item],
        {PartialExitBacktester.signal_key(item): plan},
        [
            execution_candle(0, high=110.0, low=99.0, close=105.0),
            execution_candle(1, high=130.0, low=89.0, close=100.0),
        ],
    )

    assert report.trades[0].exit_reason == "STOP_LOSS"
    assert report.trades[0].targets_hit == ()
    assert report.trades[0].realized_r < -1.0


def test_shadow_plan_journal_is_append_only_and_duplicate_safe() -> None:
    item = signal()
    plan = LiquidityTargetSelector().select(
        item,
        swings=[swing(112.0, 5)],
        pools=[external_pool()],
        fvgs=[],
        policy=ExitPolicy.VARIANT_A,
    )
    journal = SQLiteTradeJournal(":memory:")
    signal_id = journal.save_signal(item)

    first_id, first_inserted = journal.save_shadow_exit_plan(signal_id, plan)
    second_id, second_inserted = journal.save_shadow_exit_plan(signal_id, plan)

    assert first_id == second_id
    assert first_inserted is True
    assert second_inserted is False
    row = journal.all_shadow_exit_plans()[0]
    assert row["signal_id"] == signal_id
    assert row["policy"] == "VARIANT_A"
    assert row["shadow"] == 1
    assert "EXTERNAL_LIQUIDITY" in row["targets_json"]


def test_shadow_plan_journal_rejects_identity_conflicts_and_non_shadow_plans() -> None:
    item = signal()
    selector = LiquidityTargetSelector()
    original = selector.select(
        item,
        swings=[swing(112.0, 5)],
        pools=[external_pool()],
        fvgs=[],
        policy=ExitPolicy.VARIANT_A,
    )
    conflicting = selector.select(
        item,
        swings=[],
        pools=[external_pool()],
        fvgs=[],
        policy=ExitPolicy.VARIANT_A,
    )
    journal = SQLiteTradeJournal(":memory:")
    signal_id = journal.save_signal(item)
    journal.save_shadow_exit_plan(signal_id, original)

    with pytest.raises(ValueError, match="conflicting payload"):
        journal.save_shadow_exit_plan(signal_id, conflicting)
    with pytest.raises(ValueError, match="shadow exit plans only"):
        journal.save_shadow_exit_plan(signal_id, replace(original, shadow=False))


def test_shadow_failure_is_observable_but_does_not_escape_live_runner() -> None:
    class _Notifier:
        def send_signal(self, _signal) -> bool:
            return True

    class _BrokenSelector:
        def select(self, *_args, **_kwargs):
            raise RuntimeError("research-only failure")

    item = signal()
    runner = LiveRunner(
        BinanceKlineStreamer("BTCUSDT", "15m"),
        _Notifier(),
    )
    runner.target_selector = _BrokenSelector()

    runner._record_shadow_exit_plan(
        item,
        "",
        candles=[item.trigger_candle],
        swings=[],
        fvgs=[],
    )

    assert runner.diagnostics["shadow_exit_plans"] == 0
    assert runner.diagnostics["shadow_exit_plan_failures"] == 1
    assert "SHADOW_PLAN_ERROR" in runner.scan_logs[-1]["message"]
