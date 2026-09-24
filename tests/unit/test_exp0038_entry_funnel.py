import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from core.domain import Candlestick
from scripts.run_exp0038_entry_funnel import raw_fvg_locations
from scripts.validate_exp0038_entry_funnel import evaluate


ROOT = Path(__file__).resolve().parents[2]
REPORT = json.loads(
    (ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/entry_funnel_report.json").read_text(encoding="utf-8")
)
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(index: int, open_price: float, high: float, low: float, close: float) -> Candlestick:
    event_time = START + timedelta(minutes=5 * index)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="5m",
        event_time=event_time,
        available_at=event_time + timedelta(minutes=5),
        open=open_price,
        high=high,
        low=low,
        close=close,
        volume=1.0,
    )


def test_committed_entry_funnel_is_internally_consistent_and_fail_closed() -> None:
    validation = evaluate(deepcopy(REPORT))

    assert validation["status"] == "BLIND_ENTRY_FACT_FUNNEL_COMPLETE_SATURATION_REVIEW_REQUIRED"
    assert all(validation["checks"].values())
    assert validation["outcome_replay_authorized"] is False
    assert validation["production_authorized"] is False


def test_funnel_detects_tampered_entry_rate() -> None:
    report = deepcopy(REPORT)
    report["entry_fact_rate"] = "0.5000"

    validation = evaluate(report)

    assert validation["status"] == "ENTRY_FUNNEL_REPORT_INVALID"
    assert validation["checks"]["entry_fact_rate_matches"] is False


def test_fvg_is_created_at_third_close_and_first_touch_is_prefix_stable() -> None:
    source = [
        candle(0, 99, 100, 98, 99),
        candle(1, 100, 104, 99, 103),
        candle(2, 105, 108, 105, 107),
    ]
    untouched = raw_fvg_locations(source)[0]
    touch = candle(3, 107, 108, 103, 106)
    first_touch = raw_fvg_locations([*source, touch])[0]
    later = candle(4, 106, 107, 99, 100)
    with_suffix = raw_fvg_locations([*source, touch, later])[0]

    assert untouched.created_at == source[2].available_at
    assert untouched.first_touch_at is None
    assert first_touch.first_touch_at == touch.available_at
    assert with_suffix.first_touch_at == first_touch.first_touch_at
    assert first_touch.lower == Decimal("100.0")
    assert first_touch.upper == Decimal("105.0")


def test_funnel_cannot_authorize_outcomes_by_report_mutation() -> None:
    report = deepcopy(REPORT)
    report["outcome_or_trade_plan_outputs_computed"] = True

    validation = evaluate(report)

    assert validation["status"] == "ENTRY_FUNNEL_REPORT_INVALID"
    assert validation["checks"]["no_outcome_or_trade_plan"] is False
