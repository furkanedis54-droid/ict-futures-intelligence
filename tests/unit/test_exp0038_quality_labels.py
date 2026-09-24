import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from core.domain import Candlestick
from scripts.run_exp0038_entry_funnel import ResearchLocation
from scripts.run_exp0038_quality_labels import displacement_band, freshness_band
from scripts.validate_exp0038_quality_labels import evaluate


ROOT = Path(__file__).resolve().parents[2]
REPORT = json.loads(
    (ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/quality_label_report.json").read_text(encoding="utf-8")
)
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(index: int, open_price: str, high: str, low: str, close: str) -> Candlestick:
    event_time = START + timedelta(minutes=5 * index)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="5m",
        event_time=event_time,
        available_at=event_time + timedelta(minutes=5),
        open=float(open_price),
        high=float(high),
        low=float(low),
        close=float(close),
        volume=1.0,
    )


def location(impulse_event_time: datetime, created_at: datetime) -> ResearchLocation:
    return ResearchLocation(
        family="CAUSAL_FVG_V1",
        timeframe="5m",
        direction="BULLISH",
        lower=Decimal("99"),
        upper=Decimal("100"),
        created_at=created_at,
        source_event_time=impulse_event_time,
        impulse_event_time=impulse_event_time,
        first_touch_at=None,
    )


def test_committed_quality_report_is_consistent_and_fail_closed() -> None:
    validation = evaluate(deepcopy(REPORT))

    assert validation["status"] == "BLIND_QUALITY_LABELS_COMPLETE"
    assert all(validation["checks"].values())
    assert validation["outcome_replay_authorized"] is False
    assert validation["production_authorized"] is False


def test_validator_rejects_tampered_label_partition() -> None:
    report = deepcopy(REPORT)
    report["strata"]["CAUSAL_FVG_V1:5m"]["freshness_age_bands"]["LE_4H"] -= 1

    validation = evaluate(report)

    assert validation["status"] == "QUALITY_LABEL_REPORT_INVALID"
    assert validation["checks"]["label_dimensions_partition_each_stratum"] is False


def test_freshness_boundaries_are_frozen() -> None:
    created = START
    research_location = location(START, created)

    assert freshness_band(research_location, candle(48, "100", "101", "99", "100")) == "LE_4H"
    assert freshness_band(research_location, candle(144, "100", "101", "99", "100")) == "GT_4H_LE_12H"
    assert freshness_band(research_location, candle(288, "100", "101", "99", "100")) == "GT_12H_LE_24H"
    assert freshness_band(research_location, candle(289, "100", "101", "99", "100")) == "OUT_OF_CONTRACT"


def test_displacement_uses_only_preceding_closed_bars() -> None:
    history = [candle(index, "100", "101", "99", "100") for index in range(21)]
    impulse = candle(21, "100", "104", "99", "103")
    research_location = location(impulse.event_time, impulse.available_at)

    assert displacement_band(research_location, [*history, impulse]) == "ELEVATED"
    assert displacement_band(research_location, [*history, impulse, candle(22, "1", "1000", "0", "2")]) == "ELEVATED"
