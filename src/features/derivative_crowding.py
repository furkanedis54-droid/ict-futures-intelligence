"""Past-only derivative-crowding measurements with no trade authority."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING
from enum import StrEnum
from typing import Sequence

from data.derivative_observations import (
    FundingSettlement,
    OpenInterest5m,
    PerpetualKline5m,
    PremiumSnapshot,
)


class FundingTailState(StrEnum):
    LOWER_TAIL = "LOWER_TAIL"
    CENTRAL = "CENTRAL"
    UPPER_TAIL = "UPPER_TAIL"


class FundingTailStatus(StrEnum):
    READY = "READY"
    INSUFFICIENT_SETTLEMENT_HISTORY = "INSUFFICIENT_SETTLEMENT_HISTORY"
    PREMIUM_NOT_AVAILABLE = "PREMIUM_NOT_AVAILABLE"
    INVALID_SETTLEMENT_INTERVAL = "INVALID_SETTLEMENT_INTERVAL"
    INVALID_CURRENT_FUNDING_INTERVAL = "INVALID_CURRENT_FUNDING_INTERVAL"


class OIBuildupStatus(StrEnum):
    READY = "READY"
    CURRENT_OBSERVATION_NOT_AVAILABLE = "CURRENT_OBSERVATION_NOT_AVAILABLE"
    HISTORY_CONTINUITY_UNAVAILABLE = "HISTORY_CONTINUITY_UNAVAILABLE"
    NON_POSITIVE_CONTRACT_OI = "NON_POSITIVE_CONTRACT_OI"


class QuoteVolumeParticipationStatus(StrEnum):
    READY = "READY"
    CURRENT_BAR_NOT_AVAILABLE = "CURRENT_BAR_NOT_AVAILABLE"
    HISTORY_CONTINUITY_UNAVAILABLE = "HISTORY_CONTINUITY_UNAVAILABLE"


@dataclass(frozen=True, slots=True)
class FundingTailObservation:
    symbol: str
    decision_at: datetime
    status: FundingTailStatus
    required_settlement_count: int
    normalized_baseline_count: int
    state: FundingTailState | None = None
    indicative_rate_per_hour: Decimal | None = None
    lower_tail_threshold: Decimal | None = None
    upper_tail_threshold: Decimal | None = None
    latest_settlement_at: datetime | None = None
    current_interval_hours: Decimal | None = None
    interval_source: str = "ADJACENT_SETTLEMENT_EVENT_DELTA"
    percentile_method: str = "EMPIRICAL_NEAREST_RANK"


@dataclass(frozen=True, slots=True)
class OIBuildupObservation:
    symbol: str
    event_at: datetime
    decision_at: datetime
    status: OIBuildupStatus
    required_observation_count: int
    comparison_change_count: int
    missing_observation_count: int = 0
    log_change_1h: Decimal | None = None
    threshold_75th: Decimal | None = None
    positive: bool | None = None
    qualifies: bool | None = None
    source_units: str = "CONTRACTS"
    percentile_method: str = "EMPIRICAL_NEAREST_RANK"


@dataclass(frozen=True, slots=True)
class QuoteVolumeParticipationObservation:
    symbol: str
    event_at: datetime
    decision_at: datetime
    status: QuoteVolumeParticipationStatus
    baseline_bar_count: int
    required_bar_count: int
    missing_bar_count: int = 0
    quote_volume: Decimal | None = None
    threshold_90th: Decimal | None = None
    qualifies: bool | None = None
    source_units: str = "PERPETUAL_QUOTE_NOTIONAL"
    percentile_method: str = "EMPIRICAL_NEAREST_RANK"


def _utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def empirical_nearest_rank(
    values: Sequence[Decimal], percentile: Decimal
) -> Decimal:
    """Return the inclusive empirical nearest-rank percentile."""
    if not values:
        raise ValueError("percentile values must not be empty")
    if percentile <= 0 or percentile > 1:
        raise ValueError("percentile must be in (0, 1]")
    if any(not value.is_finite() for value in values):
        raise ValueError("percentile values must be finite")
    ordered = sorted(values)
    rank = int(
        (percentile * Decimal(len(ordered))).to_integral_value(
            rounding=ROUND_CEILING
        )
    )
    return ordered[rank - 1]


def required_oi_observation_count(
    *, comparison_days: int = 30, lag_intervals: int = 12
) -> int:
    if comparison_days <= 0 or lag_intervals <= 0:
        raise ValueError("comparison_days and lag_intervals must be positive")
    return comparison_days * 24 * 12 + lag_intervals + 1


def observe_quote_volume_participation(
    bars: Sequence[PerpetualKline5m],
    *,
    symbol: str,
    event_at: datetime,
    decision_at: datetime,
    baseline_bar_count: int = 2016,
) -> QuoteVolumeParticipationObservation:
    """Compare one closed bar with an excluding, past-only quote-volume window."""
    event_at = _utc(event_at, "event_at")
    decision_at = _utc(decision_at, "decision_at")
    if decision_at < event_at:
        raise ValueError("decision_at must not precede event_at")
    if event_at.second or event_at.microsecond or event_at.minute % 5:
        raise ValueError("event_at must align to a five-minute kline open")
    if baseline_bar_count <= 0:
        raise ValueError("baseline_bar_count must be positive")
    if any(item.symbol != symbol for item in bars):
        raise ValueError("all kline facts must match the requested symbol")

    required = baseline_bar_count + 1
    eligible = [
        item
        for item in bars
        if item.event_at <= event_at and item.available_at <= decision_at
    ]
    if len({item.event_at for item in eligible}) != len(eligible):
        raise ValueError("kline event times must be unique")
    by_event = {item.event_at: item for item in eligible}
    current = by_event.get(event_at)
    if current is None:
        return QuoteVolumeParticipationObservation(
            symbol=symbol,
            event_at=event_at,
            decision_at=decision_at,
            status=QuoteVolumeParticipationStatus.CURRENT_BAR_NOT_AVAILABLE,
            baseline_bar_count=baseline_bar_count,
            required_bar_count=required,
            missing_bar_count=1,
        )

    first_event = event_at - timedelta(minutes=5 * baseline_bar_count)
    expected = tuple(
        first_event + timedelta(minutes=5 * index) for index in range(required)
    )
    missing = tuple(item for item in expected if item not in by_event)
    if missing:
        return QuoteVolumeParticipationObservation(
            symbol=symbol,
            event_at=event_at,
            decision_at=decision_at,
            status=QuoteVolumeParticipationStatus.HISTORY_CONTINUITY_UNAVAILABLE,
            baseline_bar_count=baseline_bar_count,
            required_bar_count=required,
            missing_bar_count=len(missing),
        )

    baseline = [by_event[item].quote_volume for item in expected[:-1]]
    threshold = empirical_nearest_rank(baseline, Decimal("0.90"))
    return QuoteVolumeParticipationObservation(
        symbol=symbol,
        event_at=event_at,
        decision_at=decision_at,
        status=QuoteVolumeParticipationStatus.READY,
        baseline_bar_count=baseline_bar_count,
        required_bar_count=required,
        quote_volume=current.quote_volume,
        threshold_90th=threshold,
        qualifies=current.quote_volume >= threshold,
    )


def observe_oi_buildup(
    observations: Sequence[OpenInterest5m],
    *,
    symbol: str,
    event_at: datetime,
    decision_at: datetime,
    comparison_days: int = 30,
    lag_intervals: int = 12,
) -> OIBuildupObservation:
    """Measure a causal one-hour contract-OI change against a past-only window."""
    event_at = _utc(event_at, "event_at")
    decision_at = _utc(decision_at, "decision_at")
    if decision_at < event_at:
        raise ValueError("decision_at must not precede event_at")
    if event_at.second or event_at.microsecond or event_at.minute % 5:
        raise ValueError("event_at must align to a closed five-minute boundary")
    required = required_oi_observation_count(
        comparison_days=comparison_days,
        lag_intervals=lag_intervals,
    )
    comparison_count = comparison_days * 24 * 12
    if any(item.symbol != symbol for item in observations):
        raise ValueError("all OI facts must match the requested symbol")

    eligible = [
        item
        for item in observations
        if item.event_at <= event_at and item.available_at <= decision_at
    ]
    if len({item.event_at for item in eligible}) != len(eligible):
        raise ValueError("OI event times must be unique")
    by_event = {item.event_at: item for item in eligible}
    current = by_event.get(event_at)
    if current is None:
        return OIBuildupObservation(
            symbol=symbol,
            event_at=event_at,
            decision_at=decision_at,
            status=OIBuildupStatus.CURRENT_OBSERVATION_NOT_AVAILABLE,
            required_observation_count=required,
            comparison_change_count=comparison_count,
            missing_observation_count=1,
        )

    first_event = event_at - timedelta(
        days=comparison_days, minutes=5 * lag_intervals
    )
    expected = tuple(
        first_event + timedelta(minutes=5 * index) for index in range(required)
    )
    missing = tuple(item for item in expected if item not in by_event)
    if missing:
        return OIBuildupObservation(
            symbol=symbol,
            event_at=event_at,
            decision_at=decision_at,
            status=OIBuildupStatus.HISTORY_CONTINUITY_UNAVAILABLE,
            required_observation_count=required,
            comparison_change_count=comparison_count,
            missing_observation_count=len(missing),
        )
    if any(by_event[item].contracts <= 0 for item in expected):
        return OIBuildupObservation(
            symbol=symbol,
            event_at=event_at,
            decision_at=decision_at,
            status=OIBuildupStatus.NON_POSITIVE_CONTRACT_OI,
            required_observation_count=required,
            comparison_change_count=comparison_count,
        )

    lag = timedelta(minutes=5 * lag_intervals)
    comparison_start = event_at - timedelta(days=comparison_days)
    comparison_end = event_at - timedelta(minutes=5)
    comparison_changes: list[Decimal] = []
    endpoint = comparison_start
    while endpoint <= comparison_end:
        comparison_changes.append(
            (by_event[endpoint].contracts / by_event[endpoint - lag].contracts).ln()
        )
        endpoint += timedelta(minutes=5)
    current_change = (
        by_event[event_at].contracts / by_event[event_at - lag].contracts
    ).ln()
    threshold = empirical_nearest_rank(comparison_changes, Decimal("0.75"))
    positive = current_change > 0
    return OIBuildupObservation(
        symbol=symbol,
        event_at=event_at,
        decision_at=decision_at,
        status=OIBuildupStatus.READY,
        required_observation_count=required,
        comparison_change_count=len(comparison_changes),
        log_change_1h=current_change,
        threshold_75th=threshold,
        positive=positive,
        qualifies=positive and current_change >= threshold,
    )


def observe_funding_tail(
    settlements: Sequence[FundingSettlement],
    premium: PremiumSnapshot,
    *,
    decision_at: datetime,
    normalized_baseline_count: int = 90,
    lower_percentile: Decimal = Decimal("0.05"),
    upper_percentile: Decimal = Decimal("0.95"),
) -> FundingTailObservation:
    """Measure a funding tail using only facts available at ``decision_at``.

    Ninety interval-normalized observations require ninety-one raw settlements:
    each normalized rate owns the interval from its immediately preceding
    settlement. The current indicative interval is measured from the latest
    settled event to the premium snapshot's next scheduled settlement.
    """
    decision_at = _utc(decision_at, "decision_at")
    if normalized_baseline_count <= 0:
        raise ValueError("normalized_baseline_count must be positive")
    required = normalized_baseline_count + 1
    symbol = premium.symbol
    if any(item.symbol != symbol for item in settlements):
        raise ValueError("all funding facts must match the premium symbol")

    premium_available = (
        premium.event_at <= decision_at and premium.available_at <= decision_at
    )
    if not premium_available:
        return FundingTailObservation(
            symbol=symbol,
            decision_at=decision_at,
            status=FundingTailStatus.PREMIUM_NOT_AVAILABLE,
            required_settlement_count=required,
            normalized_baseline_count=normalized_baseline_count,
        )

    eligible = sorted(
        (
            item
            for item in settlements
            if item.event_at < decision_at and item.available_at <= decision_at
        ),
        key=lambda item: item.event_at,
    )
    if len({item.event_at for item in eligible}) != len(eligible):
        raise ValueError("funding settlement event times must be unique")
    if len(eligible) < required:
        return FundingTailObservation(
            symbol=symbol,
            decision_at=decision_at,
            status=FundingTailStatus.INSUFFICIENT_SETTLEMENT_HISTORY,
            required_settlement_count=required,
            normalized_baseline_count=normalized_baseline_count,
        )

    window = eligible[-required:]
    normalized: list[Decimal] = []
    for previous, current in zip(window, window[1:]):
        interval_seconds = Decimal(str((current.event_at - previous.event_at).total_seconds()))
        interval_hours = interval_seconds / Decimal(3600)
        if interval_hours <= 0:
            return FundingTailObservation(
                symbol=symbol,
                decision_at=decision_at,
                status=FundingTailStatus.INVALID_SETTLEMENT_INTERVAL,
                required_settlement_count=required,
                normalized_baseline_count=normalized_baseline_count,
            )
        normalized.append(current.funding_rate / interval_hours)

    latest = window[-1]
    current_interval_seconds = Decimal(
        str((premium.next_funding_at - latest.event_at).total_seconds())
    )
    current_interval_hours = current_interval_seconds / Decimal(3600)
    if current_interval_hours <= 0:
        return FundingTailObservation(
            symbol=symbol,
            decision_at=decision_at,
            status=FundingTailStatus.INVALID_CURRENT_FUNDING_INTERVAL,
            required_settlement_count=required,
            normalized_baseline_count=normalized_baseline_count,
            latest_settlement_at=latest.event_at,
        )

    lower = empirical_nearest_rank(normalized, lower_percentile)
    upper = empirical_nearest_rank(normalized, upper_percentile)
    current = premium.indicative_funding_rate / current_interval_hours
    if current <= lower:
        state = FundingTailState.LOWER_TAIL
    elif current >= upper:
        state = FundingTailState.UPPER_TAIL
    else:
        state = FundingTailState.CENTRAL
    return FundingTailObservation(
        symbol=symbol,
        decision_at=decision_at,
        status=FundingTailStatus.READY,
        required_settlement_count=required,
        normalized_baseline_count=normalized_baseline_count,
        state=state,
        indicative_rate_per_hour=current,
        lower_tail_threshold=lower,
        upper_tail_threshold=upper,
        latest_settlement_at=latest.event_at,
        current_interval_hours=current_interval_hours,
    )
