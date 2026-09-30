"""Causal descriptive context for derivative-crowding research.

These measurements cannot qualify, veto, rank, promote, or submit a trade.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Sequence

from core.domain import MarketTrend


class DescriptiveMetricStatus(StrEnum):
    READY = "READY"
    CURRENT_NOT_AVAILABLE = "CURRENT_NOT_AVAILABLE"
    INSUFFICIENT_HISTORY = "INSUFFICIENT_HISTORY"
    HISTORY_CONTINUITY_UNAVAILABLE = "HISTORY_CONTINUITY_UNAVAILABLE"
    NON_POSITIVE_VALUE = "NON_POSITIVE_VALUE"
    ZERO_BASELINE = "ZERO_BASELINE"
    ZERO_DISPERSION = "ZERO_DISPERSION"
    CONTEXT_NOT_AVAILABLE = "CONTEXT_NOT_AVAILABLE"


class PriceOIQuadrant(StrEnum):
    PRICE_UP_OI_UP = "PRICE_UP_OI_UP"
    PRICE_UP_OI_DOWN = "PRICE_UP_OI_DOWN"
    PRICE_DOWN_OI_UP = "PRICE_DOWN_OI_UP"
    PRICE_DOWN_OI_DOWN = "PRICE_DOWN_OI_DOWN"
    PRICE_FLAT_OI_UP = "PRICE_FLAT_OI_UP"
    PRICE_FLAT_OI_DOWN = "PRICE_FLAT_OI_DOWN"
    PRICE_UP_OI_FLAT = "PRICE_UP_OI_FLAT"
    PRICE_DOWN_OI_FLAT = "PRICE_DOWN_OI_FLAT"
    PRICE_FLAT_OI_FLAT = "PRICE_FLAT_OI_FLAT"


@dataclass(frozen=True, slots=True)
class CausalScalar:
    symbol: str
    event_at: datetime
    available_at: datetime
    value: Decimal

    def __post_init__(self) -> None:
        if not self.symbol:
            raise ValueError("symbol must not be empty")
        _utc(self.event_at, "event_at")
        _utc(self.available_at, "available_at")
        if self.available_at < self.event_at:
            raise ValueError("available_at must not precede event_at")
        if not self.value.is_finite():
            raise ValueError("value must be finite")


@dataclass(frozen=True, slots=True)
class RobustFundingZObservation:
    symbol: str
    event_at: datetime
    decision_at: datetime
    status: DescriptiveMetricStatus
    required_history_count: int
    observed_history_count: int
    median: Decimal | None = None
    median_absolute_deviation: Decimal | None = None
    robust_z: Decimal | None = None
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class VolumeSMARatioObservation:
    symbol: str
    event_at: datetime
    decision_at: datetime
    status: DescriptiveMetricStatus
    required_history_count: int
    observed_history_count: int
    current_volume: Decimal | None = None
    past_only_sma: Decimal | None = None
    ratio: Decimal | None = None
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class PriceOIQuadrantObservation:
    symbol: str
    event_at: datetime
    decision_at: datetime
    status: DescriptiveMetricStatus
    lag: timedelta
    price_log_change: Decimal | None = None
    oi_log_change: Decimal | None = None
    quadrant: PriceOIQuadrant | None = None
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class CausalRegimeFact:
    symbol: str
    timeframe: str
    event_at: datetime
    available_at: datetime
    trend: MarketTrend

    def __post_init__(self) -> None:
        if self.symbol != "BTCUSDT":
            raise ValueError("V1 regime context is pinned to BTCUSDT")
        if self.timeframe not in {"4h", "1d"}:
            raise ValueError("timeframe must be 4h or 1d")
        if not isinstance(self.trend, MarketTrend):
            raise TypeError("trend must be a MarketTrend")
        _utc(self.event_at, "event_at")
        _utc(self.available_at, "available_at")
        if self.available_at < self.event_at:
            raise ValueError("available_at must not precede event_at")


@dataclass(frozen=True, slots=True)
class BTCRegimeContextObservation:
    candidate_symbol: str
    event_at: datetime
    decision_at: datetime
    status: DescriptiveMetricStatus
    trend_4h: MarketTrend | None = None
    trend_1d: MarketTrend | None = None
    context_conflict: bool | None = None
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class CausalCandidateFact:
    candidate_id: str
    symbol: str
    direction: MarketTrend
    event_at: datetime
    available_at: datetime

    def __post_init__(self) -> None:
        if not self.candidate_id or not self.symbol:
            raise ValueError("candidate identity must not be empty")
        if not isinstance(self.direction, MarketTrend):
            raise TypeError("direction must be a MarketTrend")
        _utc(self.event_at, "event_at")
        _utc(self.available_at, "available_at")
        if self.available_at < self.event_at:
            raise ValueError("available_at must not precede event_at")


@dataclass(frozen=True, slots=True)
class CandidateClusterObservation:
    candidate_id: str
    event_at: datetime
    decision_at: datetime
    trailing_window: timedelta
    unique_candidate_count: int
    unique_symbol_count: int
    same_direction_symbol_count: int
    opposite_direction_symbol_count: int
    observation_only: bool = True


def observe_robust_funding_z(
    current: CausalScalar,
    history: Sequence[CausalScalar],
    *,
    decision_at: datetime,
    required_history_count: int = 90,
) -> RobustFundingZObservation:
    """Report a past-only median/MAD z-score over normalized funding rates."""
    decision_at = _utc(decision_at, "decision_at")
    if required_history_count <= 0:
        raise ValueError("required_history_count must be positive")
    _same_symbol(current.symbol, history)
    eligible = _eligible_prior(history, current.event_at, decision_at)
    if current.available_at > decision_at:
        return RobustFundingZObservation(
            current.symbol, current.event_at, decision_at,
            DescriptiveMetricStatus.CURRENT_NOT_AVAILABLE,
            required_history_count, len(eligible),
        )
    if len(eligible) < required_history_count:
        return RobustFundingZObservation(
            current.symbol, current.event_at, decision_at,
            DescriptiveMetricStatus.INSUFFICIENT_HISTORY,
            required_history_count, len(eligible),
        )
    values = [item.value for item in eligible[-required_history_count:]]
    median = _median(values)
    mad = _median([abs(value - median) for value in values])
    if mad == 0:
        return RobustFundingZObservation(
            current.symbol, current.event_at, decision_at,
            DescriptiveMetricStatus.ZERO_DISPERSION,
            required_history_count, len(values), median, mad,
        )
    robust_z = Decimal("0.6744897501960817") * (current.value - median) / mad
    return RobustFundingZObservation(
        current.symbol, current.event_at, decision_at,
        DescriptiveMetricStatus.READY, required_history_count, len(values),
        median, mad, robust_z,
    )


def observe_volume_sma_ratio(
    current: CausalScalar,
    history: Sequence[CausalScalar],
    *,
    decision_at: datetime,
    required_history_count: int = 20,
    bar_interval: timedelta = timedelta(minutes=5),
) -> VolumeSMARatioObservation:
    """Report current closed volume divided by an exact past-only SMA window."""
    decision_at = _utc(decision_at, "decision_at")
    if required_history_count <= 0 or bar_interval <= timedelta(0):
        raise ValueError("history count and bar interval must be positive")
    _same_symbol(current.symbol, history)
    eligible = _eligible_prior(history, current.event_at, decision_at)
    if current.available_at > decision_at:
        return VolumeSMARatioObservation(
            current.symbol, current.event_at, decision_at,
            DescriptiveMetricStatus.CURRENT_NOT_AVAILABLE,
            required_history_count, len(eligible),
        )
    by_event = {item.event_at: item for item in eligible}
    expected = tuple(
        current.event_at - bar_interval * index
        for index in range(required_history_count, 0, -1)
    )
    missing = [event_at for event_at in expected if event_at not in by_event]
    if missing:
        return VolumeSMARatioObservation(
            current.symbol, current.event_at, decision_at,
            DescriptiveMetricStatus.HISTORY_CONTINUITY_UNAVAILABLE,
            required_history_count, required_history_count - len(missing),
        )
    values = [by_event[event_at].value for event_at in expected]
    if current.value < 0 or any(value < 0 for value in values):
        raise ValueError("volume values must not be negative")
    sma = sum(values, Decimal(0)) / Decimal(required_history_count)
    if sma == 0:
        return VolumeSMARatioObservation(
            current.symbol, current.event_at, decision_at,
            DescriptiveMetricStatus.ZERO_BASELINE,
            required_history_count, len(values), current.value, sma,
        )
    return VolumeSMARatioObservation(
        current.symbol, current.event_at, decision_at,
        DescriptiveMetricStatus.READY, required_history_count, len(values),
        current.value, sma, current.value / sma,
    )


def observe_price_oi_quadrant(
    *,
    current_price: CausalScalar,
    prior_price: CausalScalar,
    current_oi: CausalScalar,
    prior_oi: CausalScalar,
    decision_at: datetime,
    lag: timedelta = timedelta(hours=1),
) -> PriceOIQuadrantObservation:
    """Classify one causal price/OI change pair without directional inference."""
    decision_at = _utc(decision_at, "decision_at")
    symbol = current_price.symbol
    if lag <= timedelta(0):
        raise ValueError("lag must be positive")
    _same_symbol(symbol, (prior_price, current_oi, prior_oi))
    if current_price.event_at != current_oi.event_at:
        raise ValueError("current price and OI event times must match")
    expected_prior = current_price.event_at - lag
    if prior_price.event_at != expected_prior or prior_oi.event_at != expected_prior:
        return PriceOIQuadrantObservation(
            symbol, current_price.event_at, decision_at,
            DescriptiveMetricStatus.HISTORY_CONTINUITY_UNAVAILABLE, lag,
        )
    facts = (current_price, prior_price, current_oi, prior_oi)
    if any(item.available_at > decision_at for item in facts):
        return PriceOIQuadrantObservation(
            symbol, current_price.event_at, decision_at,
            DescriptiveMetricStatus.CURRENT_NOT_AVAILABLE, lag,
        )
    if any(item.value <= 0 for item in facts):
        return PriceOIQuadrantObservation(
            symbol, current_price.event_at, decision_at,
            DescriptiveMetricStatus.NON_POSITIVE_VALUE, lag,
        )
    price_change = (current_price.value / prior_price.value).ln()
    oi_change = (current_oi.value / prior_oi.value).ln()
    quadrant = PriceOIQuadrant(
        f"PRICE_{_sign(price_change)}_OI_{_sign(oi_change)}"
    )
    return PriceOIQuadrantObservation(
        symbol, current_price.event_at, decision_at,
        DescriptiveMetricStatus.READY, lag, price_change, oi_change, quadrant,
    )


def observe_btc_regime_context(
    facts: Sequence[CausalRegimeFact],
    *,
    candidate_symbol: str,
    event_at: datetime,
    decision_at: datetime,
) -> BTCRegimeContextObservation:
    """Attach latest causal BTC 4H/D1 labels without creating a veto."""
    event_at = _utc(event_at, "event_at")
    decision_at = _utc(decision_at, "decision_at")
    eligible = [
        item for item in facts
        if item.event_at <= event_at and item.available_at <= decision_at
    ]
    latest = {
        timeframe: max(
            (item for item in eligible if item.timeframe == timeframe),
            key=lambda item: (item.available_at, item.event_at),
            default=None,
        )
        for timeframe in ("4h", "1d")
    }
    if latest["4h"] is None or latest["1d"] is None:
        return BTCRegimeContextObservation(
            candidate_symbol, event_at, decision_at,
            DescriptiveMetricStatus.CONTEXT_NOT_AVAILABLE,
        )
    trend_4h = latest["4h"].trend
    trend_1d = latest["1d"].trend
    conflict = (
        trend_4h is not MarketTrend.NEUTRAL
        and trend_1d is not MarketTrend.NEUTRAL
        and trend_4h is not trend_1d
    )
    return BTCRegimeContextObservation(
        candidate_symbol, event_at, decision_at,
        DescriptiveMetricStatus.READY, trend_4h, trend_1d, conflict,
    )


def observe_candidate_cluster(
    subject: CausalCandidateFact,
    candidates: Sequence[CausalCandidateFact],
    *,
    decision_at: datetime,
    trailing_window: timedelta = timedelta(minutes=5),
) -> CandidateClusterObservation:
    """Count causally available same-window candidates without veto authority."""
    decision_at = _utc(decision_at, "decision_at")
    if trailing_window < timedelta(0):
        raise ValueError("trailing_window must not be negative")
    if subject.available_at > decision_at:
        raise ValueError("subject candidate must be available by decision_at")
    ids = [item.candidate_id for item in candidates]
    if len(ids) != len(set(ids)):
        raise ValueError("candidate_id values must be unique")
    if subject.candidate_id not in set(ids):
        raise ValueError("subject candidate must be present")
    lower = subject.event_at - trailing_window
    eligible = [
        item for item in candidates
        if lower <= item.event_at <= subject.event_at
        and item.available_at <= decision_at
    ]
    symbols_by_direction: dict[MarketTrend, set[str]] = {}
    for item in eligible:
        symbols_by_direction.setdefault(item.direction, set()).add(item.symbol)
    all_symbols = {item.symbol for item in eligible}
    same = symbols_by_direction.get(subject.direction, set())
    opposite = {
        item.symbol for item in eligible if item.direction is not subject.direction
    }
    return CandidateClusterObservation(
        subject.candidate_id,
        subject.event_at,
        decision_at,
        trailing_window,
        len(eligible),
        len(all_symbols),
        len(same),
        len(opposite),
    )


def _eligible_prior(
    history: Sequence[CausalScalar],
    event_at: datetime,
    decision_at: datetime,
) -> list[CausalScalar]:
    eligible = [
        item for item in history
        if item.event_at < event_at and item.available_at <= decision_at
    ]
    event_times = [item.event_at for item in eligible]
    if len(event_times) != len(set(event_times)):
        raise ValueError("eligible event times must be unique")
    return sorted(eligible, key=lambda item: item.event_at)


def _same_symbol(symbol: str, facts: Sequence[object]) -> None:
    if any(getattr(item, "symbol", None) != symbol for item in facts):
        raise ValueError("all facts must match the requested symbol")


def _median(values: Sequence[Decimal]) -> Decimal:
    ordered = sorted(values)
    midpoint = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[midpoint]
    return (ordered[midpoint - 1] + ordered[midpoint]) / Decimal(2)


def _sign(value: Decimal) -> str:
    if value > 0:
        return "UP"
    if value < 0:
        return "DOWN"
    return "FLAT"


def _utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError(f"{field} must use UTC")
    return value
