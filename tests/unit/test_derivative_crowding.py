from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from data.derivative_observations import FundingSettlement, PremiumSnapshot
from features.derivative_crowding import (
    FundingTailState,
    FundingTailStatus,
    empirical_nearest_rank,
    observe_funding_tail,
)


UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)
HASH = "a" * 64


def settlement(index: int, *, interval_hours: int, hourly_rate: Decimal) -> FundingSettlement:
    event_at = START + timedelta(hours=index * interval_hours)
    return FundingSettlement(
        symbol="BTCUSDT",
        event_at=event_at,
        received_at=event_at + timedelta(seconds=1),
        available_at=event_at + timedelta(seconds=1),
        raw_sha256=HASH,
        funding_rate=hourly_rate * Decimal(interval_hours),
        mark_price=Decimal("100"),
    )


def uniform_history() -> list[FundingSettlement]:
    return [
        settlement(
            index,
            interval_hours=8,
            hourly_rate=Decimal(max(index, 1)) / Decimal("1000000"),
        )
        for index in range(91)
    ]


def premium(
    last: FundingSettlement,
    *,
    hourly_rate: Decimal,
    interval_hours: int = 8,
    available_delay: timedelta = timedelta(minutes=1),
) -> PremiumSnapshot:
    event_at = last.event_at + timedelta(hours=1)
    return PremiumSnapshot(
        symbol=last.symbol,
        event_at=event_at,
        received_at=event_at + available_delay,
        available_at=event_at + available_delay,
        raw_sha256=HASH,
        mark_price=Decimal("101"),
        index_price=Decimal("100"),
        basis=Decimal("1"),
        indicative_funding_rate=hourly_rate * Decimal(interval_hours),
        interest_rate=Decimal("0"),
        next_funding_at=last.event_at + timedelta(hours=interval_hours),
    )


def test_empirical_nearest_rank_freezes_inclusive_tail_boundaries() -> None:
    values = [Decimal(index) for index in range(1, 91)]

    assert empirical_nearest_rank(values, Decimal("0.05")) == Decimal(5)
    assert empirical_nearest_rank(values, Decimal("0.95")) == Decimal(86)


def test_funding_tail_requires_91_settlements_for_90_normalized_values() -> None:
    history = uniform_history()
    current = premium(history[-1], hourly_rate=Decimal("0.000005"))
    decision_at = current.available_at

    insufficient = observe_funding_tail(history[1:], current, decision_at=decision_at)
    ready = observe_funding_tail(history, current, decision_at=decision_at)

    assert insufficient.status is FundingTailStatus.INSUFFICIENT_SETTLEMENT_HISTORY
    assert insufficient.required_settlement_count == 91
    assert ready.status is FundingTailStatus.READY
    assert ready.normalized_baseline_count == 90
    assert ready.lower_tail_threshold == Decimal("0.000005")
    assert ready.upper_tail_threshold == Decimal("0.000086")
    assert ready.state is FundingTailState.LOWER_TAIL


def test_funding_normalization_uses_each_actual_adjacent_interval() -> None:
    history: list[FundingSettlement] = []
    event_at = START
    for index in range(91):
        interval = 4 if index % 2 else 8
        if index:
            event_at += timedelta(hours=interval)
        hourly_rate = Decimal(max(index, 1)) / Decimal("1000000")
        history.append(FundingSettlement(
            symbol="BTCUSDT",
            event_at=event_at,
            received_at=event_at + timedelta(seconds=1),
            available_at=event_at + timedelta(seconds=1),
            raw_sha256=HASH,
            funding_rate=hourly_rate * Decimal(interval),
            mark_price=Decimal("100"),
        ))
    current = premium(history[-1], hourly_rate=Decimal("0.000086"), interval_hours=4)

    result = observe_funding_tail(history, current, decision_at=current.available_at)

    assert result.status is FundingTailStatus.READY
    assert result.current_interval_hours == Decimal(4)
    assert result.state is FundingTailState.UPPER_TAIL


def test_future_or_late_funding_facts_cannot_rewrite_prefix_observation() -> None:
    history = uniform_history()
    current = premium(history[-1], hourly_rate=Decimal("0.000050"))
    decision_at = current.available_at
    first = observe_funding_tail(history, current, decision_at=decision_at)
    assert first.state is FundingTailState.CENTRAL
    future = settlement(1000, interval_hours=8, hourly_rate=Decimal("-1"))
    late_known = FundingSettlement(
        symbol="BTCUSDT",
        event_at=history[-2].event_at,
        received_at=decision_at + timedelta(hours=1),
        available_at=decision_at + timedelta(hours=1),
        raw_sha256="b" * 64,
        funding_rate=Decimal("-100"),
        mark_price=Decimal("100"),
    )

    later = observe_funding_tail(
        history[:-2] + [history[-1], future, late_known],
        current,
        decision_at=decision_at,
    )

    assert later.status is FundingTailStatus.INSUFFICIENT_SETTLEMENT_HISTORY
    assert observe_funding_tail(
        history + [future], current, decision_at=decision_at
    ) == first


def test_premium_must_be_available_and_current_interval_must_be_positive() -> None:
    history = uniform_history()
    unavailable = premium(
        history[-1],
        hourly_rate=Decimal("0"),
        available_delay=timedelta(hours=2),
    )
    decision_at = unavailable.event_at + timedelta(minutes=1)
    assert observe_funding_tail(
        history, unavailable, decision_at=decision_at
    ).status is FundingTailStatus.PREMIUM_NOT_AVAILABLE

    invalid = PremiumSnapshot(
        symbol="BTCUSDT",
        event_at=history[-1].event_at + timedelta(minutes=1),
        received_at=history[-1].event_at + timedelta(minutes=2),
        available_at=history[-1].event_at + timedelta(minutes=2),
        raw_sha256=HASH,
        mark_price=Decimal("101"),
        index_price=Decimal("100"),
        basis=Decimal("1"),
        indicative_funding_rate=Decimal("0"),
        interest_rate=Decimal("0"),
        next_funding_at=history[-1].event_at,
    )
    assert observe_funding_tail(
        history, invalid, decision_at=invalid.available_at
    ).status is FundingTailStatus.INVALID_CURRENT_FUNDING_INTERVAL


def test_duplicate_settlement_times_fail_closed() -> None:
    history = uniform_history()
    current = premium(history[-1], hourly_rate=Decimal("0"))

    with pytest.raises(ValueError, match="event times must be unique"):
        observe_funding_tail(
            history + [history[-1]], current, decision_at=current.available_at
        )
