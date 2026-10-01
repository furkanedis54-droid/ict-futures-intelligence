"""Causal, descriptive sweep and funding-timing metadata.

These facts have no candidate eligibility, veto, sizing, or order authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum


class TimingMetricStatus(StrEnum):
    READY = "READY"
    CURRENT_NOT_AVAILABLE = "CURRENT_NOT_AVAILABLE"
    HISTORY_CONTINUITY_UNAVAILABLE = "HISTORY_CONTINUITY_UNAVAILABLE"
    SETTLEMENT_TIMESTAMP_PASSED = "SETTLEMENT_TIMESTAMP_PASSED"


class SweepSide(StrEnum):
    ABOVE_LEVEL = "ABOVE_LEVEL"
    BELOW_LEVEL = "BELOW_LEVEL"


@dataclass(frozen=True, slots=True)
class CausalSweepFact:
    symbol: str
    level_id: str
    side: SweepSide
    level_confirmed_at: datetime
    observation_started_at: datetime
    sweep_event_at: datetime
    available_at: datetime
    reference_price: Decimal
    extreme_price: Decimal

    def __post_init__(self) -> None:
        if not self.symbol or self.symbol != self.symbol.upper():
            raise ValueError("symbol must be non-empty uppercase")
        if not self.level_id:
            raise ValueError("level_id must not be empty")
        if not isinstance(self.side, SweepSide):
            raise TypeError("side must be a SweepSide")
        for field in (
            "level_confirmed_at",
            "observation_started_at",
            "sweep_event_at",
            "available_at",
        ):
            _utc(getattr(self, field), field)
        if self.level_confirmed_at > self.observation_started_at:
            raise ValueError("level must be confirmed before observation starts")
        if self.observation_started_at >= self.sweep_event_at:
            raise ValueError("sweep must follow observation start")
        if self.available_at < self.sweep_event_at:
            raise ValueError("available_at must not precede sweep_event_at")
        for field in ("reference_price", "extreme_price"):
            value = getattr(self, field)
            if not value.is_finite() or value <= 0:
                raise ValueError(f"{field} must be finite and positive")
        if (
            self.side is SweepSide.ABOVE_LEVEL
            and self.extreme_price < self.reference_price
        ) or (
            self.side is SweepSide.BELOW_LEVEL
            and self.extreme_price > self.reference_price
        ):
            raise ValueError("extreme_price conflicts with sweep side")


@dataclass(frozen=True, slots=True)
class SweepVelocityObservation:
    symbol: str
    level_id: str
    sweep_event_at: datetime
    decision_at: datetime
    status: TimingMetricStatus
    elapsed_seconds: Decimal | None = None
    overshoot_bps: Decimal | None = None
    closed_bar_velocity_bps_per_minute: Decimal | None = None
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class CausalFundingTimingFact:
    symbol: str
    event_at: datetime
    available_at: datetime
    indicative_funding_rate: Decimal
    next_funding_at: datetime

    def __post_init__(self) -> None:
        if not self.symbol or self.symbol != self.symbol.upper():
            raise ValueError("symbol must be non-empty uppercase")
        for field in ("event_at", "available_at", "next_funding_at"):
            _utc(getattr(self, field), field)
        if self.available_at < self.event_at:
            raise ValueError("available_at must not precede event_at")
        if self.next_funding_at < self.event_at:
            raise ValueError("next_funding_at must not precede event_at")
        if not self.indicative_funding_rate.is_finite():
            raise ValueError("indicative_funding_rate must be finite")


@dataclass(frozen=True, slots=True)
class FundingTimingObservation:
    symbol: str
    event_at: datetime
    decision_at: datetime
    status: TimingMetricStatus
    expected_snapshot_interval: timedelta
    next_funding_at: datetime | None = None
    seconds_to_next_funding: Decimal | None = None
    snapshot_age_seconds: Decimal | None = None
    indicative_funding_rate: Decimal | None = None
    prior_indicative_funding_rate: Decimal | None = None
    indicative_rate_change_per_hour: Decimal | None = None
    observation_only: bool = True


def observe_sweep_velocity(
    fact: CausalSweepFact, *, decision_at: datetime
) -> SweepVelocityObservation:
    """Describe closed-bar sweep travel; this is not tick or fill latency."""
    decision_at = _utc(decision_at, "decision_at")
    if fact.available_at > decision_at:
        return SweepVelocityObservation(
            fact.symbol,
            fact.level_id,
            fact.sweep_event_at,
            decision_at,
            TimingMetricStatus.CURRENT_NOT_AVAILABLE,
        )
    elapsed_seconds = _seconds(fact.sweep_event_at - fact.observation_started_at)
    overshoot = abs(fact.extreme_price - fact.reference_price)
    overshoot_bps = overshoot / fact.reference_price * Decimal(10_000)
    velocity = overshoot_bps / (elapsed_seconds / Decimal(60))
    return SweepVelocityObservation(
        fact.symbol,
        fact.level_id,
        fact.sweep_event_at,
        decision_at,
        TimingMetricStatus.READY,
        elapsed_seconds,
        overshoot_bps,
        velocity,
    )


def observe_funding_timing(
    current: CausalFundingTimingFact,
    prior: CausalFundingTimingFact,
    *,
    decision_at: datetime,
    expected_snapshot_interval: timedelta = timedelta(minutes=5),
) -> FundingTimingObservation:
    """Describe settlement proximity and past-to-current indicative-rate velocity."""
    decision_at = _utc(decision_at, "decision_at")
    if expected_snapshot_interval <= timedelta(0):
        raise ValueError("expected_snapshot_interval must be positive")
    if current.symbol != prior.symbol:
        raise ValueError("funding facts must share one symbol")
    if current.available_at > decision_at or prior.available_at > decision_at:
        return _funding_unavailable(
            current, decision_at, expected_snapshot_interval,
            TimingMetricStatus.CURRENT_NOT_AVAILABLE,
        )
    if current.event_at - prior.event_at != expected_snapshot_interval:
        return _funding_unavailable(
            current, decision_at, expected_snapshot_interval,
            TimingMetricStatus.HISTORY_CONTINUITY_UNAVAILABLE,
        )
    if decision_at > current.next_funding_at:
        return _funding_unavailable(
            current, decision_at, expected_snapshot_interval,
            TimingMetricStatus.SETTLEMENT_TIMESTAMP_PASSED,
        )
    interval_hours = _seconds(expected_snapshot_interval) / Decimal(3600)
    seconds_to_funding = _seconds(current.next_funding_at - decision_at)
    snapshot_age = _seconds(decision_at - current.available_at)
    rate_velocity = (
        current.indicative_funding_rate - prior.indicative_funding_rate
    ) / interval_hours
    return FundingTimingObservation(
        current.symbol,
        current.event_at,
        decision_at,
        TimingMetricStatus.READY,
        expected_snapshot_interval,
        current.next_funding_at,
        seconds_to_funding,
        snapshot_age,
        current.indicative_funding_rate,
        prior.indicative_funding_rate,
        rate_velocity,
    )


def _funding_unavailable(
    current: CausalFundingTimingFact,
    decision_at: datetime,
    interval: timedelta,
    status: TimingMetricStatus,
) -> FundingTimingObservation:
    return FundingTimingObservation(
        current.symbol,
        current.event_at,
        decision_at,
        status,
        interval,
    )


def _seconds(value: timedelta) -> Decimal:
    return (
        Decimal(value.days * 86_400 + value.seconds)
        + Decimal(value.microseconds) / Decimal(1_000_000)
    )


def _utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError(f"{field} must use UTC")
    return value
