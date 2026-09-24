import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from core.domain import SwingPoint, SwingType
from scripts.run_exp0038_blind_annotation import MinuteBar
from scripts.run_exp0038_trade_plan_feasibility import (
    _invalidated_before_entry,
    _load_checkpoint,
    _write_checkpoint,
    daily_trend_at,
    frequency_metrics,
)
from scripts.validate_exp0038_trade_plan_feasibility import REPORT_PATH, evaluate


UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def _swing(kind: SwingType, price: float, day: int, confirmed_day: int) -> SwingPoint:
    return SwingPoint(
        symbol="BTCUSDT",
        timeframe="1d",
        swing_type=kind,
        price=price,
        event_time=START + timedelta(days=day),
        confirmed_at=START + timedelta(days=confirmed_day),
        bar_index=day,
    )


def _bar(index: int, *, low: str = "99", high: str = "101") -> MinuteBar:
    event = START + timedelta(minutes=index)
    return MinuteBar(
        event_time=event,
        available_at=event + timedelta(minutes=1),
        open=Decimal("100"),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal("100"),
    )


def test_daily_trend_ignores_unconfirmed_future_swings() -> None:
    swings = [
        _swing(SwingType.SWING_HIGH, 100, 0, 2),
        _swing(SwingType.SWING_LOW, 80, 1, 3),
        _swing(SwingType.SWING_HIGH, 110, 2, 4),
        _swing(SwingType.SWING_LOW, 90, 3, 5),
    ]
    assert daily_trend_at(swings, START + timedelta(days=4))[0] == "UNRESOLVED"
    assert daily_trend_at(swings, START + timedelta(days=5))[0] == "BULLISH"


def test_prefix_only_invalidation_uses_bars_available_by_entry() -> None:
    bars = (_bar(0), _bar(1), _bar(2, low="95"))
    available = [bar.available_at for bar in bars]
    assert _invalidated_before_entry(
        direction="BULLISH",
        invalidation=Decimal("98"),
        raid_available_at=bars[0].available_at,
        entry_at=bars[1].available_at,
        bars=bars,
        available_times=available,
    ) is False
    assert _invalidated_before_entry(
        direction="BULLISH",
        invalidation=Decimal("98"),
        raid_available_at=bars[0].available_at,
        entry_at=bars[2].available_at,
        bars=bars,
        available_times=available,
    ) is True


def test_frequency_deduplicates_simultaneous_route_confirmations() -> None:
    metrics = frequency_metrics(
        [START, START, START + timedelta(hours=2)], exposure_days=Decimal("365")
    )
    assert metrics["distinct_confirmation_timestamps"] == 2
    assert metrics["median_interarrival_hours"] == 2.0


def test_checkpoint_is_atomic_and_hash_scoped() -> None:
    path = Path("artifacts/test-exp0038-trade-plan-feasibility/btcusdt.json")
    try:
        _write_checkpoint(path, "key-v1", {"plan_variant_count": 3})
        assert _load_checkpoint(path, "key-v1") == {"plan_variant_count": 3}
        assert _load_checkpoint(path, "key-v2") is None
    finally:
        path.unlink(missing_ok=True)


def test_committed_report_is_valid_and_outcomes_remain_closed() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    result = evaluate(deepcopy(report))
    assert result["status"] == "BLIND_TRADE_PLAN_FEASIBILITY_VALID"
    assert all(result["checks"].values())
    assert result["outcome_replay_authorized"] is False
    assert result["production_authorized"] is False


def test_validator_rejects_tampered_partition_and_outcome_field() -> None:
    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    report["partitions"]["HELD_OUT"]["stage_counts"]["base_opportunities"] += 1
    report["pnl"] = 1
    result = evaluate(report)
    assert result["status"] == "BLIND_TRADE_PLAN_FEASIBILITY_INVALID"
    assert result["checks"]["held_out_summary_reconciles"] is False
    assert result["checks"]["no_outcome_fields"] is False
