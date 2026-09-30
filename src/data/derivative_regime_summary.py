"""Outcome-independent causal regime coverage summary for BTCUSDT."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from enum import StrEnum
from typing import Any, Mapping, Sequence


class DirectionState(StrEnum):
    UP = "UP"
    DOWN = "DOWN"
    FLAT = "FLAT"


class RelativeState(StrEnum):
    HIGH = "HIGH"
    LOW = "LOW"
    EQUAL = "EQUAL"


class FourHourState(StrEnum):
    UP_DOMINANT = "UP_DOMINANT"
    DOWN_DOMINANT = "DOWN_DOMINANT"
    MIXED = "MIXED"


@dataclass(frozen=True, slots=True)
class RegimeBar:
    event_at: datetime
    available_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    quote_volume: Decimal
    quality: str

    def __post_init__(self) -> None:
        for field in ("event_at", "available_at"):
            value = _utc(getattr(self, field), field)
            object.__setattr__(self, field, value)
        if self.available_at < self.event_at:
            raise ValueError("available_at must not precede event_at")
        if self.quality not in {"LIVE", "RECOVERED"}:
            raise ValueError("quality must be LIVE or RECOVERED")
        if any(
            not value.is_finite() or value <= 0
            for value in (self.open, self.high, self.low, self.close)
        ):
            raise ValueError("OHLC values must be finite and positive")
        if self.low > min(self.open, self.close) or self.high < max(
            self.open, self.close
        ):
            raise ValueError("OHLC ordering is invalid")
        if not self.quote_volume.is_finite() or self.quote_volume < 0:
            raise ValueError("quote_volume must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class RegimePolicy:
    bar_interval_minutes: int
    bars_per_day: int
    bars_per_four_hours: int
    baseline_days: int
    minimum_evaluation_days: int
    meaningful_state_share: Decimal
    minimum_distinct_signatures: int
    maximum_signature_share: Decimal
    minimum_transition_count: int

    @classmethod
    def from_mapping(cls, value: Mapping[str, Any]) -> "RegimePolicy":
        policy = cls(
            bar_interval_minutes=int(value["bar_interval_minutes"]),
            bars_per_day=int(value["bars_per_day"]),
            bars_per_four_hours=int(value["bars_per_four_hours"]),
            baseline_days=int(value["baseline_days"]),
            minimum_evaluation_days=int(value["minimum_evaluation_days"]),
            meaningful_state_share=Decimal(str(value["meaningful_state_share"])),
            minimum_distinct_signatures=int(value["minimum_distinct_signatures"]),
            maximum_signature_share=Decimal(str(value["maximum_signature_share"])),
            minimum_transition_count=int(value["minimum_transition_count"]),
        )
        if min(
            policy.bar_interval_minutes,
            policy.bars_per_day,
            policy.bars_per_four_hours,
            policy.baseline_days,
            policy.minimum_evaluation_days,
            policy.minimum_distinct_signatures,
            policy.minimum_transition_count,
        ) <= 0:
            raise ValueError("regime policy counts must be positive")
        if policy.bar_interval_minutes * policy.bars_per_day != 1440:
            raise ValueError("bars_per_day must cover one UTC day")
        if policy.bar_interval_minutes * policy.bars_per_four_hours != 240:
            raise ValueError("bars_per_four_hours must cover four hours")
        if not Decimal(0) < policy.meaningful_state_share <= Decimal("0.5"):
            raise ValueError("meaningful_state_share must be in (0, 0.5]")
        if not Decimal(0) < policy.maximum_signature_share <= Decimal(1):
            raise ValueError("maximum_signature_share must be in (0, 1]")
        return policy


def summarize_regime(
    bars: Sequence[RegimeBar],
    *,
    cutoff_at: datetime,
    policy: RegimePolicy,
) -> dict[str, Any]:
    """Summarize coverage without consuming any candidate or outcome fact."""
    cutoff_at = _utc(cutoff_at, "cutoff_at")
    eligible = [
        bar for bar in bars
        if bar.event_at < cutoff_at and bar.available_at <= cutoff_at
    ]
    times = [bar.event_at for bar in eligible]
    if len(times) != len(set(times)):
        raise ValueError("eligible BTC regime bars must have unique event times")
    by_day: dict[date, list[RegimeBar]] = {}
    for bar in eligible:
        by_day.setdefault(bar.event_at.date(), []).append(bar)

    latest_closed_day = (cutoff_at - timedelta(microseconds=1)).date()
    complete: dict[date, tuple[RegimeBar, ...]] = {}
    incomplete: list[str] = []
    interval = timedelta(minutes=policy.bar_interval_minutes)
    for day, rows in sorted(by_day.items()):
        day_end = datetime.combine(day + timedelta(days=1), time(), timezone.utc)
        if day_end > cutoff_at:
            continue
        ordered = tuple(sorted(rows, key=lambda item: item.event_at))
        expected = tuple(
            datetime.combine(day, time(), timezone.utc) + interval * index
            for index in range(policy.bars_per_day)
        )
        if tuple(item.event_at for item in ordered) == expected:
            complete[day] = ordered
        else:
            incomplete.append(day.isoformat())

    run_days = _latest_contiguous_days(tuple(sorted(complete)))
    daily = [_daily_fact(day, complete[day], policy) for day in run_days]
    required_days = policy.baseline_days + policy.minimum_evaluation_days
    if len(daily) < required_days:
        return _unavailable(
            cutoff_at=cutoff_at,
            complete_days=len(complete),
            contiguous_days=len(daily),
            required_days=required_days,
            incomplete_days=incomplete,
            latest_closed_day=latest_closed_day,
            recovered_bar_count=sum(bar.quality == "RECOVERED" for bar in eligible),
        )

    observations = []
    for index in range(policy.baseline_days, len(daily)):
        current = daily[index]
        baseline = daily[index - policy.baseline_days:index]
        volatility = _relative(
            current["realized_variance"],
            _median([item["realized_variance"] for item in baseline]),
        )
        participation = _relative(
            current["quote_volume"],
            _median([item["quote_volume"] for item in baseline]),
        )
        signature = "|".join((
            current["daily_direction"], volatility.value, participation.value
        ))
        observations.append({
            "day": current["day"],
            "daily_direction": current["daily_direction"],
            "four_hour_state": current["four_hour_state"],
            "volatility_state": volatility.value,
            "participation_state": participation.value,
            "signature": signature,
        })

    counts = {
        "daily_direction": Counter(item["daily_direction"] for item in observations),
        "four_hour_state": Counter(item["four_hour_state"] for item in observations),
        "volatility_state": Counter(item["volatility_state"] for item in observations),
        "participation_state": Counter(
            item["participation_state"] for item in observations
        ),
        "signature": Counter(item["signature"] for item in observations),
    }
    total = len(observations)
    meaningful = {
        family: sum(
            Decimal(count) / Decimal(total) >= policy.meaningful_state_share
            for count in counts[family].values()
        )
        for family in ("daily_direction", "volatility_state", "participation_state")
    }
    transitions = sum(
        current["signature"] != previous["signature"]
        for previous, current in zip(observations, observations[1:])
    )
    maximum_signature_share = max(counts["signature"].values()) / total
    broad_checks = {
        "minimum_evaluation_days": total >= policy.minimum_evaluation_days,
        "direction_has_two_meaningful_states": meaningful["daily_direction"] >= 2,
        "volatility_has_two_meaningful_states": meaningful["volatility_state"] >= 2,
        "participation_has_two_meaningful_states": (
            meaningful["participation_state"] >= 2
        ),
        "minimum_distinct_signatures": (
            len(counts["signature"]) >= policy.minimum_distinct_signatures
        ),
        "maximum_signature_share": (
            Decimal(str(maximum_signature_share)) <= policy.maximum_signature_share
        ),
        "minimum_transition_count": transitions >= policy.minimum_transition_count,
    }
    status = "BROAD" if all(broad_checks.values()) else "NARROW"
    return {
        "schema_version": 1,
        "policy_id": "DERIVATIVE_REGIME_SUMMARY_V1",
        "status": status,
        "reason": "ALL_BREADTH_CHECKS_PASS" if status == "BROAD" else "ONE_OR_MORE_BREADTH_CHECKS_FAIL",
        "cutoff_at": cutoff_at.isoformat(),
        "outcome_independent": True,
        "definitions_frozen": True,
        "outcomes_read": False,
        "strategy_candidates_read": False,
        "summary": {
            "subject": "BTCUSDT",
            "complete_day_count": len(complete),
            "latest_contiguous_day_count": len(daily),
            "evaluation_day_count": total,
            "evaluation_start": observations[0]["day"],
            "evaluation_end": observations[-1]["day"],
            "incomplete_days": incomplete,
            "recovered_bar_count": sum(
                bar.quality == "RECOVERED" for bar in eligible
            ),
            "state_counts": {
                family: dict(sorted(counter.items()))
                for family, counter in counts.items()
            },
            "meaningful_state_counts": meaningful,
            "signature_transition_count": transitions,
            "maximum_signature_share": maximum_signature_share,
            "broad_checks": broad_checks,
        },
    }


def _daily_fact(day: date, bars: Sequence[RegimeBar], policy: RegimePolicy) -> dict[str, Any]:
    four_hour = []
    for start in range(0, policy.bars_per_day, policy.bars_per_four_hours):
        block = bars[start:start + policy.bars_per_four_hours]
        four_hour.append(_direction(block[-1].close - block[0].open))
    up = four_hour.count(DirectionState.UP)
    down = four_hour.count(DirectionState.DOWN)
    four_hour_state = (
        FourHourState.UP_DOMINANT if up > down
        else FourHourState.DOWN_DOMINANT if down > up
        else FourHourState.MIXED
    )
    realized_variance = sum(
        ((bar.close / bar.open).ln()) ** 2 for bar in bars
    )
    return {
        "day": day.isoformat(),
        "daily_direction": _direction(bars[-1].close - bars[0].open).value,
        "four_hour_state": four_hour_state.value,
        "realized_variance": realized_variance,
        "quote_volume": sum((bar.quote_volume for bar in bars), Decimal(0)),
    }


def _latest_contiguous_days(days: Sequence[date]) -> tuple[date, ...]:
    if not days:
        return ()
    start = len(days) - 1
    while start > 0 and days[start] - days[start - 1] == timedelta(days=1):
        start -= 1
    return tuple(days[start:])


def _direction(change: Decimal) -> DirectionState:
    return DirectionState.UP if change > 0 else DirectionState.DOWN if change < 0 else DirectionState.FLAT


def _relative(value: Decimal, baseline: Decimal) -> RelativeState:
    return RelativeState.HIGH if value > baseline else RelativeState.LOW if value < baseline else RelativeState.EQUAL


def _median(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    return ordered[midpoint] if len(ordered) % 2 else (
        ordered[midpoint - 1] + ordered[midpoint]
    ) / Decimal(2)


def _unavailable(
    *, cutoff_at: datetime, complete_days: int, contiguous_days: int,
    required_days: int, incomplete_days: list[str], latest_closed_day: date,
    recovered_bar_count: int,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "policy_id": "DERIVATIVE_REGIME_SUMMARY_V1",
        "status": "UNAVAILABLE",
        "reason": "INSUFFICIENT_CONTIGUOUS_COMPLETE_DAYS",
        "cutoff_at": cutoff_at.isoformat(),
        "outcome_independent": True,
        "definitions_frozen": True,
        "outcomes_read": False,
        "strategy_candidates_read": False,
        "summary": {
            "subject": "BTCUSDT",
            "complete_day_count": complete_days,
            "latest_contiguous_day_count": contiguous_days,
            "required_contiguous_day_count": required_days,
            "latest_closed_day": latest_closed_day.isoformat(),
            "incomplete_days": incomplete_days,
            "recovered_bar_count": recovered_bar_count,
        },
    }


def _utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(timezone.utc)
