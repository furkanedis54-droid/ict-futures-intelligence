from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from features.derivative_crowding_event_timing import (
    CausalFundingTimingFact,
    CausalSweepFact,
    SweepSide,
    TimingMetricStatus,
    observe_funding_timing,
    observe_sweep_velocity,
)


UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def test_sweep_velocity_is_closed_bar_causal_and_direction_symmetric() -> None:
    above = CausalSweepFact(
        "ETHUSDT", "high-1", SweepSide.ABOVE_LEVEL,
        START, START + timedelta(minutes=5), START + timedelta(minutes=15),
        START + timedelta(minutes=15, seconds=1),
        Decimal("100"), Decimal("101"),
    )
    result = observe_sweep_velocity(above, decision_at=above.available_at)
    assert result.status is TimingMetricStatus.READY
    assert result.elapsed_seconds == Decimal(600)
    assert result.overshoot_bps == Decimal(100)
    assert result.closed_bar_velocity_bps_per_minute == Decimal(10)
    assert result.observation_only is True

    below = CausalSweepFact(
        "ETHUSDT", "low-1", SweepSide.BELOW_LEVEL,
        START, START + timedelta(minutes=5), START + timedelta(minutes=15),
        START + timedelta(minutes=15, seconds=1),
        Decimal("100"), Decimal("99"),
    )
    assert observe_sweep_velocity(
        below, decision_at=below.available_at
    ).overshoot_bps == result.overshoot_bps


def test_late_sweep_fact_cannot_appear_at_earlier_decision() -> None:
    fact = CausalSweepFact(
        "ETHUSDT", "high-1", SweepSide.ABOVE_LEVEL,
        START, START + timedelta(minutes=5), START + timedelta(minutes=15),
        START + timedelta(minutes=20), Decimal("100"), Decimal("101"),
    )
    result = observe_sweep_velocity(
        fact, decision_at=START + timedelta(minutes=16)
    )
    assert result.status is TimingMetricStatus.CURRENT_NOT_AVAILABLE
    assert result.closed_bar_velocity_bps_per_minute is None


def _funding(index: int, rate: str) -> CausalFundingTimingFact:
    event_at = START + timedelta(minutes=5 * index)
    return CausalFundingTimingFact(
        "ETHUSDT",
        event_at,
        event_at + timedelta(seconds=1),
        Decimal(rate),
        START + timedelta(hours=8),
    )


def test_funding_timing_uses_exact_prior_snapshot_and_decision_clock() -> None:
    prior = _funding(0, "0.0001")
    current = _funding(1, "0.0002")
    decision_at = current.available_at + timedelta(seconds=59)
    result = observe_funding_timing(
        current, prior, decision_at=decision_at
    )
    assert result.status is TimingMetricStatus.READY
    assert result.snapshot_age_seconds == Decimal(59)
    assert result.seconds_to_next_funding == Decimal(28_440)
    assert result.indicative_rate_change_per_hour == Decimal("0.0012")
    assert result.observation_only is True


def test_funding_timing_fails_closed_on_gap_late_or_passed_settlement() -> None:
    prior = _funding(0, "0.0001")
    current = _funding(2, "0.0002")
    gap = observe_funding_timing(
        current, prior, decision_at=current.available_at
    )
    assert gap.status is TimingMetricStatus.HISTORY_CONTINUITY_UNAVAILABLE

    late = observe_funding_timing(
        current, prior, decision_at=START
    )
    assert late.status is TimingMetricStatus.CURRENT_NOT_AVAILABLE

    exact = _funding(1, "0.0002")
    passed = observe_funding_timing(
        exact, prior, decision_at=START + timedelta(hours=8, seconds=1)
    )
    assert passed.status is TimingMetricStatus.SETTLEMENT_TIMESTAMP_PASSED


def test_invalid_sweep_geometry_and_non_utc_times_are_rejected() -> None:
    with pytest.raises(ValueError, match="conflicts"):
        CausalSweepFact(
            "ETHUSDT", "high-1", SweepSide.ABOVE_LEVEL,
            START, START + timedelta(minutes=5), START + timedelta(minutes=10),
            START + timedelta(minutes=10), Decimal("100"), Decimal("99"),
        )
    with pytest.raises(ValueError, match="UTC"):
        CausalFundingTimingFact(
            "ETHUSDT", datetime(2026, 1, 1), START, Decimal("0"),
            START + timedelta(hours=8),
        )
