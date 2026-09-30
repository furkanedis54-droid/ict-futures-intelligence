from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from data.derivative_regime_summary import RegimeBar, RegimePolicy, summarize_regime


UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)
POLICY = RegimePolicy.from_mapping({
    "bar_interval_minutes": 5,
    "bars_per_day": 288,
    "bars_per_four_hours": 48,
    "baseline_days": 14,
    "minimum_evaluation_days": 14,
    "meaningful_state_share": "0.20",
    "minimum_distinct_signatures": 4,
    "maximum_signature_share": "0.60",
    "minimum_transition_count": 3,
})


def day_bars(day_index: int, *, up: bool, volatile: bool, active: bool) -> list[RegimeBar]:
    result = []
    step = Decimal("2") if volatile else Decimal("0.1")
    if not up:
        step = -step
    volume = Decimal("200") if active else Decimal("20")
    for index in range(288):
        event_at = START + timedelta(days=day_index, minutes=5 * index)
        open_price = Decimal("100")
        close = open_price + step
        result.append(RegimeBar(
            event_at=event_at,
            available_at=event_at + timedelta(minutes=5, seconds=1),
            open=open_price,
            high=max(open_price, close) + Decimal("0.01"),
            low=min(open_price, close) - Decimal("0.01"),
            close=close,
            quote_volume=volume,
            quality="LIVE",
        ))
    return result


def diverse_bars() -> list[RegimeBar]:
    bars = []
    for day in range(14):
        bars.extend(day_bars(day, up=True, volatile=False, active=False))
    for offset in range(14):
        pattern = offset % 8
        bars.extend(day_bars(
            14 + offset,
            up=bool(pattern & 1),
            volatile=bool(pattern & 2),
            active=bool(pattern & 4),
        ))
    return bars


def test_insufficient_complete_days_are_unavailable() -> None:
    bars = day_bars(0, up=True, volatile=False, active=False)
    result = summarize_regime(
        bars, cutoff_at=START + timedelta(days=1, seconds=2), policy=POLICY
    )
    assert result["status"] == "UNAVAILABLE"
    assert result["outcomes_read"] is False


def test_diverse_causal_period_is_broad() -> None:
    result = summarize_regime(
        diverse_bars(), cutoff_at=START + timedelta(days=28, seconds=2), policy=POLICY
    )
    assert result["status"] == "BROAD"
    assert result["summary"]["evaluation_day_count"] == 14
    assert all(result["summary"]["broad_checks"].values())
    assert result["strategy_candidates_read"] is False


def test_one_sided_period_is_narrow() -> None:
    bars = []
    for day in range(28):
        bars.extend(day_bars(day, up=True, volatile=False, active=False))
    result = summarize_regime(
        bars, cutoff_at=START + timedelta(days=28, seconds=2), policy=POLICY
    )
    assert result["status"] == "NARROW"
    assert result["summary"]["broad_checks"][
        "direction_has_two_meaningful_states"
    ] is False


def test_future_suffix_cannot_rewrite_cutoff_summary() -> None:
    bars = diverse_bars()
    cutoff = START + timedelta(days=28, seconds=2)
    base = summarize_regime(bars, cutoff_at=cutoff, policy=POLICY)
    future = day_bars(28, up=False, volatile=True, active=True)
    assert summarize_regime(
        [*bars, *future], cutoff_at=cutoff, policy=POLICY
    ) == base


def test_late_source_bar_is_not_available_at_the_cutoff() -> None:
    bars = diverse_bars()
    cutoff = START + timedelta(days=28, seconds=2)
    bars[-1] = replace(bars[-1], available_at=cutoff + timedelta(minutes=1))
    result = summarize_regime(bars, cutoff_at=cutoff, policy=POLICY)
    assert result["status"] == "UNAVAILABLE"
    assert "2026-01-28" in result["summary"]["incomplete_days"]


def test_latest_contiguous_run_does_not_bridge_a_missing_day() -> None:
    bars = []
    for day in range(29):
        if day != 20:
            bars.extend(day_bars(day, up=True, volatile=False, active=False))
    result = summarize_regime(
        bars, cutoff_at=START + timedelta(days=29, seconds=2), policy=POLICY
    )
    assert result["status"] == "UNAVAILABLE"
    assert result["summary"]["latest_contiguous_day_count"] == 8
