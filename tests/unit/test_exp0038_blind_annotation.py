import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from scripts.run_exp0038_blind_annotation import (
    MinuteBar,
    annotate,
    build_session_range,
    first_raids,
    load_bars,
)


SESSION = {
    "interpretation_id": "TEST_SESSION",
    "timezone": "UTC",
    "local_start": "00:00:00",
    "local_end": "01:00:00",
}
DAY = date(2026, 1, 2)
START = datetime(2026, 1, 2, tzinfo=timezone.utc)


def bar(index: int, *, high: str = "101", low: str = "99", close: str = "100") -> MinuteBar:
    event_time = START + timedelta(minutes=index)
    return MinuteBar(
        event_time=event_time,
        available_at=event_time + timedelta(minutes=1),
        open=Decimal("100"),
        high=Decimal(high),
        low=Decimal(low),
        close=Decimal(close),
    )


def test_session_range_is_unavailable_until_every_source_bar_has_closed() -> None:
    bars = tuple(bar(index) for index in range(60))

    assert build_session_range(
        bars, DAY, SESSION, evaluated_at=START + timedelta(minutes=59)
    ) is None
    complete = build_session_range(
        bars, DAY, SESSION, evaluated_at=START + timedelta(hours=1)
    )

    assert complete is not None
    assert complete.available_at == START + timedelta(hours=1)
    assert complete.bar_count == 60


def test_missing_minute_fails_closed_instead_of_publishing_false_extrema() -> None:
    bars = tuple(bar(index) for index in range(60) if index != 31)

    assert build_session_range(
        bars, DAY, SESSION, evaluated_at=START + timedelta(hours=1)
    ) is None


def test_future_suffix_cannot_revise_published_session_range() -> None:
    prefix = tuple(bar(index) for index in range(60))
    published = build_session_range(
        prefix, DAY, SESSION, evaluated_at=START + timedelta(hours=1)
    )
    suffix = (bar(60, high="500", low="1", close="250"),)
    replayed = build_session_range(
        prefix + suffix, DAY, SESSION, evaluated_at=START + timedelta(hours=2)
    )

    assert replayed == published


def test_raid_is_confirmed_at_detector_close_and_first_fact_is_prefix_stable() -> None:
    session_range = build_session_range(
        tuple(bar(index) for index in range(60)),
        DAY,
        SESSION,
        evaluated_at=START + timedelta(hours=1),
    )
    assert session_range is not None
    first = bar(60, high="102", low="100", close="100.5")
    later = bar(61, high="110", low="98", close="99")

    prefix_facts = first_raids(
        (first,),
        session_range,
        observation_end_utc=START + timedelta(hours=2),
        evaluated_at=first.available_at,
    )
    suffix_facts = first_raids(
        (first, later),
        session_range,
        observation_end_utc=START + timedelta(hours=2),
        evaluated_at=later.available_at,
    )

    prefix_high = next(fact for fact in prefix_facts if fact.side == "HIGH")
    suffix_high = next(fact for fact in suffix_facts if fact.side == "HIGH")
    assert prefix_high == suffix_high
    assert prefix_high.available_at == first.available_at
    assert prefix_high.close_back_inside is True


def test_committed_blind_report_is_reproducible_and_contains_no_outcomes() -> None:
    root = Path(__file__).resolve().parents[2]
    definitions = json.loads(
        (root / "experiments/EXP-0038-trader-intraday-playbook-specification/definitions_v1.json").read_text(encoding="utf-8")
    )
    committed = json.loads(
        (root / "experiments/EXP-0038-trader-intraday-playbook-specification/blind_annotation_report.json").read_text(encoding="utf-8")
    )

    generated = annotate(load_bars(root / "data/btc_1m.csv"), definitions)

    assert generated == committed
    assert generated["outcome_or_strategy_outputs_computed"] is False
    assert "pnl" in generated["excluded_measurements"]
