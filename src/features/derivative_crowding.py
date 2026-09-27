"""Past-only derivative-crowding measurements with no trade authority."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
from enum import StrEnum
from typing import Sequence

from data.derivative_observations import FundingSettlement, PremiumSnapshot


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
