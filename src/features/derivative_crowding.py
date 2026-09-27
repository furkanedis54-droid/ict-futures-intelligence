"""Past-only derivative-crowding measurements with no trade authority."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR
from enum import StrEnum
from math import isfinite
from typing import Sequence

from core.domain import (
    Candlestick,
    FVGType,
    FairValueGap,
    MarketTrend,
    SwingPoint,
    SwingType,
)
from data.derivative_observations import (
    FundingSettlement,
    InstrumentSnapshot,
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


class FirstSwingRaidStatus(StrEnum):
    RAID_RECLAIMED = "RAID_RECLAIMED"
    FIRST_TRADE_THROUGH_NOT_RECLAIMED = "FIRST_TRADE_THROUGH_NOT_RECLAIMED"
    NO_TRADE_THROUGH = "NO_TRADE_THROUGH"
    DATA_CONTINUITY_UNAVAILABLE = "DATA_CONTINUITY_UNAVAILABLE"


class PostRaidMSSStatus(StrEnum):
    CONFIRMED = "CONFIRMED"
    WAITING = "WAITING"
    EXPIRED = "EXPIRED"
    INTERNAL_SWING_UNAVAILABLE = "INTERNAL_SWING_UNAVAILABLE"
    DATA_CONTINUITY_UNAVAILABLE = "DATA_CONTINUITY_UNAVAILABLE"


class RaidToMSSFVGStatus(StrEnum):
    OWNED = "OWNED"
    NO_ELIGIBLE_FVG = "NO_ELIGIBLE_FVG"
    DATA_CONTINUITY_UNAVAILABLE = "DATA_CONTINUITY_UNAVAILABLE"


class FVGRejectionStatus(StrEnum):
    WAITING = "WAITING"
    REJECTION_CONFIRMED = "REJECTION_CONFIRMED"
    CLOSE_BEYOND_RAID_EXTREME = "CLOSE_BEYOND_RAID_EXTREME"
    FVG_FULLY_MITIGATED = "FVG_FULLY_MITIGATED"
    FIRST_TOUCH_NO_REJECTION = "FIRST_TOUCH_NO_REJECTION"
    ENTRY_EXPIRED = "ENTRY_EXPIRED"
    DATA_CONTINUITY_UNAVAILABLE = "DATA_CONTINUITY_UNAVAILABLE"


class FiveMinuteEntryReferenceStatus(StrEnum):
    WAITING_FOR_EXACT_BAR_CLOSE = "WAITING_FOR_EXACT_BAR_CLOSE"
    OWNED = "OWNED"
    ENTRY_DATA_UNAVAILABLE = "ENTRY_DATA_UNAVAILABLE"


class StructuralStopStatus(StrEnum):
    READY = "READY"
    TICK_METADATA_UNAVAILABLE = "TICK_METADATA_UNAVAILABLE"
    TICK_METADATA_INVALID = "TICK_METADATA_INVALID"
    INVALID_STOP_GEOMETRY = "INVALID_STOP_GEOMETRY"


class CausalTargetStatus(StrEnum):
    OWNED = "OWNED"
    NO_CAUSAL_DESTINATION = "NO_CAUSAL_DESTINATION"


class PayoffGeometryStatus(StrEnum):
    ELIGIBLE_REFERENCE_PLAN = "ELIGIBLE_REFERENCE_PLAN"
    INSUFFICIENT_NET_ROOM = "INSUFFICIENT_NET_ROOM"
    INVALID_PAYOFF_GEOMETRY = "INVALID_PAYOFF_GEOMETRY"


class CostStressStatus(StrEnum):
    READY = "READY"


class CrowdingEpisodeLifecycleStatus(StrEnum):
    ACTIVE = "ACTIVE"
    REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT = "REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT"
    FUNDING_EPISODE_EXPIRED_OR_RESET = "FUNDING_EPISODE_EXPIRED_OR_RESET"
    FIRST_TRADE_THROUGH_NOT_RECLAIMED = "FIRST_TRADE_THROUGH_NOT_RECLAIMED"
    CLOSE_BEYOND_RAID_EXTREME = "CLOSE_BEYOND_RAID_EXTREME"
    MSS_EXPIRED = "MSS_EXPIRED"
    PARTICIPATION_NOT_CONFIRMED = "PARTICIPATION_NOT_CONFIRMED"
    NO_ELIGIBLE_FVG = "NO_ELIGIBLE_FVG"
    FVG_FULLY_MITIGATED = "FVG_FULLY_MITIGATED"
    FIRST_TOUCH_NO_REJECTION = "FIRST_TOUCH_NO_REJECTION"
    ENTRY_EXPIRED_OR_MISSING_CONTIGUOUS_BAR = (
        "ENTRY_EXPIRED_OR_MISSING_CONTIGUOUS_BAR"
    )
    NO_CAUSAL_DESTINATION = "NO_CAUSAL_DESTINATION"
    INSUFFICIENT_NET_ROOM = "INSUFFICIENT_NET_ROOM"
    ELIGIBLE_REFERENCE_PLAN = "ELIGIBLE_REFERENCE_PLAN"


class FundingEpisodeMachineStatus(StrEnum):
    AWAITING_INITIAL_CENTRAL = "AWAITING_INITIAL_CENTRAL"
    ARMED_FOR_TAIL = "ARMED_FOR_TAIL"
    EPISODE_ACTIVE = "EPISODE_ACTIVE"
    AWAITING_SETTLED_CENTRAL_RESET = "AWAITING_SETTLED_CENTRAL_RESET"


class FundingEpisodeTerminationReason(StrEnum):
    MAXIMUM_24H_EPISODE_EXPIRED = "MAXIMUM_24H_EPISODE_EXPIRED"
    CENTRAL_SETTLEMENT_RESET = "CENTRAL_SETTLEMENT_RESET"
    LIFECYCLE_TERMINAL = "LIFECYCLE_TERMINAL"


_EPISODE_TERMINAL_PRECEDENCE = (
    CrowdingEpisodeLifecycleStatus.REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT,
    CrowdingEpisodeLifecycleStatus.FUNDING_EPISODE_EXPIRED_OR_RESET,
    CrowdingEpisodeLifecycleStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED,
    CrowdingEpisodeLifecycleStatus.CLOSE_BEYOND_RAID_EXTREME,
    CrowdingEpisodeLifecycleStatus.MSS_EXPIRED,
    CrowdingEpisodeLifecycleStatus.PARTICIPATION_NOT_CONFIRMED,
    CrowdingEpisodeLifecycleStatus.NO_ELIGIBLE_FVG,
    CrowdingEpisodeLifecycleStatus.FVG_FULLY_MITIGATED,
    CrowdingEpisodeLifecycleStatus.FIRST_TOUCH_NO_REJECTION,
    CrowdingEpisodeLifecycleStatus.ENTRY_EXPIRED_OR_MISSING_CONTIGUOUS_BAR,
    CrowdingEpisodeLifecycleStatus.NO_CAUSAL_DESTINATION,
    CrowdingEpisodeLifecycleStatus.INSUFFICIENT_NET_ROOM,
    CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN,
)


@dataclass(frozen=True, slots=True)
class FundingTailObservation:
    symbol: str
    event_at: datetime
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
class FundingEpisodeResetObservation:
    symbol: str
    settlement_at: datetime
    available_at: datetime
    state: FundingTailState
    complete_settlement: bool = True


@dataclass(frozen=True, slots=True)
class FundingEpisodeStartObservation:
    episode_key: str
    symbol: str
    episode_started_at: datetime
    available_at: datetime
    episode_expires_at: datetime
    tail_state: FundingTailState
    prior_state: FundingTailState
    squeeze_direction: MarketTrend
    funding_tail: FundingTailObservation
    transition_rule: str = "FIRST_CONTIGUOUS_CENTRAL_TO_TAIL_TRANSITION"
    maximum_episode_hours: int = 24
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class FundingEpisodeTerminationObservation:
    episode_key: str
    symbol: str
    terminal_at: datetime
    reason: FundingEpisodeTerminationReason
    lifecycle_status: CrowdingEpisodeLifecycleStatus | None = None
    observation_only: bool = True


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


@dataclass(frozen=True, slots=True)
class FirstSwingRaidObservation:
    symbol: str
    target: SwingPoint
    episode_started_at: datetime
    observed_through_event_at: datetime
    decision_at: datetime
    status: FirstSwingRaidStatus
    expected_bar_count: int
    missing_bar_count: int = 0
    first_trade_through_bar: Candlestick | None = None
    strict_first_trade_through_terminal: bool = True


@dataclass(frozen=True, slots=True)
class PostRaidMSSObservation:
    symbol: str
    squeeze_direction: MarketTrend
    reversal_direction: MarketTrend
    raid_bar: Candlestick
    observed_through_event_at: datetime
    decision_at: datetime
    status: PostRaidMSSStatus
    maximum_closed_bars: int = 6
    observed_bar_count: int = 0
    missing_bar_count: int = 0
    broken_internal_swing: SwingPoint | None = None
    confirmation_bar: Candlestick | None = None


@dataclass(frozen=True, slots=True)
class RaidToMSSFVGObservation:
    symbol: str
    reversal_direction: MarketTrend
    raid_bar: Candlestick
    mss_bar: Candlestick
    decision_at: datetime
    status: RaidToMSSFVGStatus
    expected_bar_count: int
    missing_bar_count: int = 0
    directional_candidate_count: int = 0
    owned_fvg: FairValueGap | None = None
    source_bars: tuple[Candlestick, Candlestick, Candlestick] | None = None
    ownership_rule: str = "EARLIEST_DIRECTIONAL_THREE_CANDLE_FVG"


@dataclass(frozen=True, slots=True)
class FVGRejectionObservation:
    symbol: str
    reversal_direction: MarketTrend
    owned_fvg: FairValueGap
    raid_bar: Candlestick
    decision_at: datetime
    observed_through_event_at: datetime
    status: FVGRejectionStatus
    maximum_touch_delay_closed_bars: int
    observed_bar_count: int
    missing_bar_count: int = 0
    first_touch_bar: Candlestick | None = None
    terminal_bar: Candlestick | None = None
    rejection_rule: str = "CLOSE_BACK_BEYOND_PROXIMAL_EDGE"


@dataclass(frozen=True, slots=True)
class FiveMinuteEntryReferenceObservation:
    symbol: str
    direction: MarketTrend
    rejection_bar: Candlestick
    decision_at: datetime
    expected_entry_at: datetime
    expected_evidence_available_at: datetime
    status: FiveMinuteEntryReferenceStatus
    reference_entry_at: datetime | None = None
    evidence_available_at: datetime | None = None
    reference_open_price: float | None = None
    observation_only: bool = True
    ownership_rule: str = "NEXT_EXACTLY_CONTIGUOUS_5M_OPEN"


@dataclass(frozen=True, slots=True)
class StructuralStopObservation:
    symbol: str
    venue: str
    direction: MarketTrend
    decision_at: datetime
    reference_entry_at: datetime
    reference_entry_price: Decimal
    raid_extreme: Decimal
    status: StructuralStopStatus
    tick_size: Decimal | None = None
    tick_snapshot_at: datetime | None = None
    tick_available_at: datetime | None = None
    stop_price: Decimal | None = None
    stop_distance: Decimal | None = None
    adverse_tick_count: int = 1
    rounding_rule: str = "DIRECTIONAL_GRID_THEN_ONE_ADVERSE_TICK"
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class CausalTargetObservation:
    symbol: str
    direction: MarketTrend
    decision_at: datetime
    reference_entry_at: datetime
    reference_entry_price: Decimal
    status: CausalTargetStatus
    target_swing: SwingPoint | None = None
    target_price: Decimal | None = None
    target_timeframe: str | None = None
    target_confirmed_at: datetime | None = None
    hierarchy_rank: int | None = None
    hierarchy_rule: str = "NEAREST_1H_EXTERNAL_SWING_THEN_4H_FALLBACK"
    tie_break_rule: str = "LATEST_CONFIRMATION_EVENT_INDEX"
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class PayoffGeometryObservation:
    symbol: str
    direction: MarketTrend
    decision_at: datetime
    reference_entry_at: datetime
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal
    status: PayoffGeometryStatus
    raw_risk: Decimal
    raw_reward: Decimal
    gross_rr: Decimal | None = None
    one_x_round_trip_bps: Decimal = Decimal("12")
    commission_bps_per_fill: Decimal = Decimal("4")
    adverse_slippage_bps_per_fill: Decimal = Decimal("2")
    adverse_entry_price: Decimal | None = None
    adverse_target_price: Decimal | None = None
    adverse_slippage_amount: Decimal | None = None
    commission_amount: Decimal | None = None
    one_x_cost_amount: Decimal | None = None
    net_reward_1x: Decimal | None = None
    net_rr_1x: Decimal | None = None
    minimum_net_rr_1x: Decimal = Decimal("1.5")
    funding_included: bool = False
    holding_path_read: bool = False
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class CostStressPoint:
    multiplier: int
    commission_bps_per_fill: Decimal
    adverse_slippage_bps_per_fill: Decimal
    adverse_entry_price: Decimal
    adverse_target_price: Decimal
    adverse_slippage_amount: Decimal
    commission_amount: Decimal
    total_cost_amount: Decimal
    net_reward: Decimal
    net_rr: Decimal
    survives_1_5r: bool


@dataclass(frozen=True, slots=True)
class CostStressObservation:
    symbol: str
    direction: MarketTrend
    decision_at: datetime
    reference_entry_at: datetime
    entry_price: Decimal
    stop_price: Decimal
    target_price: Decimal
    raw_risk: Decimal
    raw_reward: Decimal
    gross_rr: Decimal
    one_x_eligibility_status: PayoffGeometryStatus
    status: CostStressStatus
    points: tuple[CostStressPoint, CostStressPoint, CostStressPoint]
    multipliers: tuple[int, int, int] = (1, 2, 3)
    stress_changes_eligibility: bool = False
    funding_included: bool = False
    holding_path_read: bool = False
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class CrowdingEpisodeLifecycleObservation:
    episode_key: str
    symbol: str
    episode_started_at: datetime
    episode_expires_at: datetime
    prior_funding_state: FundingTailState
    squeeze_direction: MarketTrend
    reversal_direction: MarketTrend
    decision_at: datetime
    status: CrowdingEpisodeLifecycleStatus
    stage: str
    terminal: bool
    terminal_at: datetime | None
    reason_code: str
    episode_start: FundingEpisodeStartObservation
    funding_tail: FundingTailObservation
    oi_buildup: OIBuildupObservation
    funding_reset: FundingEpisodeResetObservation | None = None
    raid: FirstSwingRaidObservation | None = None
    participation: tuple[QuoteVolumeParticipationObservation, ...] = ()
    mss: PostRaidMSSObservation | None = None
    fvg: RaidToMSSFVGObservation | None = None
    rejection: FVGRejectionObservation | None = None
    entry: FiveMinuteEntryReferenceObservation | None = None
    stop: StructuralStopObservation | None = None
    target: CausalTargetObservation | None = None
    payoff: PayoffGeometryObservation | None = None
    cost_stress: CostStressObservation | None = None
    reference_plan_count: int = 0
    maximum_plans_per_episode: int = 1
    terminal_precedence: tuple[CrowdingEpisodeLifecycleStatus, ...] = (
        _EPISODE_TERMINAL_PRECEDENCE
    )
    funding_or_path_outcome_read: bool = False
    observation_only: bool = True


@dataclass(frozen=True, slots=True)
class FundingEpisodeMachineObservation:
    symbol: str
    decision_at: datetime
    status: FundingEpisodeMachineStatus
    episode_starts: tuple[FundingEpisodeStartObservation, ...]
    terminations: tuple[FundingEpisodeTerminationObservation, ...]
    active_episode: FundingEpisodeStartObservation | None = None
    central_reference_event_at: datetime | None = None
    last_terminal_at: datetime | None = None
    last_reset_available_at: datetime | None = None
    suppressed_tail_observation_count: int = 0
    unavailable_observation_count: int = 0
    continuity_break_count: int = 0
    exact_redelivery_count: int = 0
    future_suffix_ignored_count: int = 0
    observation_only: bool = True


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


def select_nearest_confirmed_four_hour_swing(
    eligible_swings: Sequence[SwingPoint],
    *,
    symbol: str,
    squeeze_direction: MarketTrend,
    reference_price: float,
    as_of: datetime,
) -> SwingPoint | None:
    """Select a deterministic nearest directional 4H target known at ``as_of``."""
    as_of = _utc(as_of, "as_of")
    if not isinstance(squeeze_direction, MarketTrend):
        raise TypeError("squeeze_direction must be a MarketTrend")
    if squeeze_direction is MarketTrend.NEUTRAL:
        raise ValueError("squeeze_direction must be BULLISH or BEARISH")
    if not isfinite(reference_price) or reference_price <= 0:
        raise ValueError("reference_price must be finite and positive")
    if any(
        item.symbol != symbol or item.timeframe != "4h"
        for item in eligible_swings
    ):
        raise ValueError("eligible swings must match the requested 4H stream")
    if len(set(eligible_swings)) != len(eligible_swings):
        raise ValueError("eligible swings must not contain duplicates")

    if squeeze_direction is MarketTrend.BULLISH:
        candidates = [
            item
            for item in eligible_swings
            if item.confirmed_at <= as_of
            and item.swing_type is SwingType.SWING_HIGH
            and item.price > reference_price
        ]
    else:
        candidates = [
            item
            for item in eligible_swings
            if item.confirmed_at <= as_of
            and item.swing_type is SwingType.SWING_LOW
            and item.price < reference_price
        ]
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda item: (
            abs(item.price - reference_price),
            -item.confirmed_at.timestamp(),
            -item.event_time.timestamp(),
            -item.bar_index,
        ),
    )


def observe_first_five_minute_swing_raid(
    bars: Sequence[Candlestick],
    *,
    target: SwingPoint,
    episode_started_at: datetime,
    observed_through_event_at: datetime,
    decision_at: datetime,
) -> FirstSwingRaidObservation:
    """Own the first 5m trade-through attempt against a preconfirmed 4H swing."""
    episode_started_at = _utc(episode_started_at, "episode_started_at")
    observed_through_event_at = _utc(
        observed_through_event_at, "observed_through_event_at"
    )
    decision_at = _utc(decision_at, "decision_at")
    for name, value in (
        ("episode_started_at", episode_started_at),
        ("observed_through_event_at", observed_through_event_at),
    ):
        if value.second or value.microsecond or value.minute % 5:
            raise ValueError(f"{name} must align to a five-minute bar open")
    if observed_through_event_at < episode_started_at:
        raise ValueError("observed_through_event_at must not precede episode start")
    if decision_at < observed_through_event_at:
        raise ValueError("decision_at must not precede the observed-through event")
    if target.timeframe != "4h":
        raise ValueError("target must be a confirmed 4H swing")
    if target.confirmed_at > episode_started_at:
        raise ValueError("target must be confirmed before the episode starts")
    if any(item.symbol != target.symbol or item.timeframe != "5m" for item in bars):
        raise ValueError("raid bars must match the target symbol and use 5m")

    relevant = [
        item
        for item in bars
        if episode_started_at <= item.event_time <= observed_through_event_at
        and item.available_at <= decision_at
    ]
    if len({item.event_time for item in relevant}) != len(relevant):
        raise ValueError("raid bar event times must be unique")
    expected_count = int(
        (observed_through_event_at - episode_started_at).total_seconds() // 300
    ) + 1
    by_event = {item.event_time: item for item in relevant}
    expected = tuple(
        episode_started_at + timedelta(minutes=5 * index)
        for index in range(expected_count)
    )
    missing = tuple(item for item in expected if item not in by_event)
    if missing:
        return FirstSwingRaidObservation(
            symbol=target.symbol,
            target=target,
            episode_started_at=episode_started_at,
            observed_through_event_at=observed_through_event_at,
            decision_at=decision_at,
            status=FirstSwingRaidStatus.DATA_CONTINUITY_UNAVAILABLE,
            expected_bar_count=expected_count,
            missing_bar_count=len(missing),
        )

    ordered = [by_event[item] for item in expected]
    if target.swing_type is SwingType.SWING_HIGH:
        first = next((item for item in ordered if item.high > target.price), None)
        reclaimed = first is not None and first.close <= target.price
    else:
        first = next((item for item in ordered if item.low < target.price), None)
        reclaimed = first is not None and first.close >= target.price
    if first is None:
        status = FirstSwingRaidStatus.NO_TRADE_THROUGH
    elif reclaimed:
        status = FirstSwingRaidStatus.RAID_RECLAIMED
    else:
        status = FirstSwingRaidStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED
    return FirstSwingRaidObservation(
        symbol=target.symbol,
        target=target,
        episode_started_at=episode_started_at,
        observed_through_event_at=observed_through_event_at,
        decision_at=decision_at,
        status=status,
        expected_bar_count=expected_count,
        first_trade_through_bar=first,
    )


def observe_post_raid_mss(
    bars: Sequence[Candlestick],
    internal_swings: Sequence[SwingPoint],
    *,
    raid_bar: Candlestick,
    squeeze_direction: MarketTrend,
    observed_through_event_at: datetime,
    decision_at: datetime,
) -> PostRaidMSSObservation:
    """Observe a strict close through the latest pre-open internal swing."""
    observed_through_event_at = _utc(
        observed_through_event_at, "observed_through_event_at"
    )
    decision_at = _utc(decision_at, "decision_at")
    if not isinstance(squeeze_direction, MarketTrend):
        raise TypeError("squeeze_direction must be a MarketTrend")
    if squeeze_direction is MarketTrend.NEUTRAL:
        raise ValueError("squeeze_direction must be BULLISH or BEARISH")
    if raid_bar.timeframe != "5m":
        raise ValueError("raid_bar must use the 5m timeframe")
    first_event = raid_bar.event_time + timedelta(minutes=5)
    final_event = raid_bar.event_time + timedelta(minutes=30)
    if observed_through_event_at < first_event:
        raise ValueError("observation boundary must include a post-raid bar")
    if observed_through_event_at > final_event:
        raise ValueError("MSS observation boundary cannot exceed six bars")
    if (
        observed_through_event_at.second
        or observed_through_event_at.microsecond
        or observed_through_event_at.minute % 5
    ):
        raise ValueError("observed_through_event_at must align to a 5m bar open")
    if decision_at < observed_through_event_at + timedelta(minutes=5):
        raise ValueError("decision_at must include the observed-through bar close")
    if any(
        item.symbol != raid_bar.symbol or item.timeframe != "5m" for item in bars
    ):
        raise ValueError("MSS bars must match the raid 5m stream")
    if any(
        item.symbol != raid_bar.symbol or item.timeframe != "5m"
        for item in internal_swings
    ):
        raise ValueError("internal swings must match the raid 5m stream")
    if len(set(internal_swings)) != len(internal_swings):
        raise ValueError("internal swings must not contain duplicates")

    observed_count = int(
        (observed_through_event_at - raid_bar.event_time).total_seconds() // 300
    )
    expected = tuple(
        first_event + timedelta(minutes=5 * index)
        for index in range(observed_count)
    )
    relevant = [
        item
        for item in bars
        if first_event <= item.event_time <= observed_through_event_at
        and item.available_at <= decision_at
    ]
    if len({item.event_time for item in relevant}) != len(relevant):
        raise ValueError("MSS bar event times must be unique")
    by_event = {item.event_time: item for item in relevant}
    missing = tuple(item for item in expected if item not in by_event)
    reversal = (
        MarketTrend.BEARISH
        if squeeze_direction is MarketTrend.BULLISH
        else MarketTrend.BULLISH
    )
    common = {
        "symbol": raid_bar.symbol,
        "squeeze_direction": squeeze_direction,
        "reversal_direction": reversal,
        "raid_bar": raid_bar,
        "observed_through_event_at": observed_through_event_at,
        "decision_at": decision_at,
        "observed_bar_count": observed_count,
    }
    if missing:
        return PostRaidMSSObservation(
            **common,
            status=PostRaidMSSStatus.DATA_CONTINUITY_UNAVAILABLE,
            missing_bar_count=len(missing),
        )

    required_type = (
        SwingType.SWING_LOW
        if reversal is MarketTrend.BEARISH
        else SwingType.SWING_HIGH
    )
    anchor_seen = False
    for event_at in expected:
        bar = by_event[event_at]
        eligible = [
            item
            for item in internal_swings
            if item.swing_type is required_type
            and item.confirmed_at <= bar.event_time
            and item.event_time < bar.event_time
        ]
        if not eligible:
            continue
        anchor_seen = True
        anchor = max(
            eligible,
            key=lambda item: (
                item.confirmed_at,
                item.event_time,
                item.bar_index,
            ),
        )
        confirmed = (
            bar.close < anchor.price
            if reversal is MarketTrend.BEARISH
            else bar.close > anchor.price
        )
        if confirmed:
            return PostRaidMSSObservation(
                **common,
                status=PostRaidMSSStatus.CONFIRMED,
                broken_internal_swing=anchor,
                confirmation_bar=bar,
            )

    complete_window = observed_through_event_at == final_event
    if complete_window and not anchor_seen:
        status = PostRaidMSSStatus.INTERNAL_SWING_UNAVAILABLE
    elif complete_window:
        status = PostRaidMSSStatus.EXPIRED
    else:
        status = PostRaidMSSStatus.WAITING
    return PostRaidMSSObservation(**common, status=status)


def observe_earliest_raid_to_mss_fvg(
    bars: Sequence[Candlestick],
    *,
    mss: PostRaidMSSObservation,
    decision_at: datetime,
) -> RaidToMSSFVGObservation:
    """Own the earliest reversal-direction FVG created from raid through MSS."""
    from engine.imbalance import FVGDetector

    decision_at = _utc(decision_at, "decision_at")
    if mss.status is not PostRaidMSSStatus.CONFIRMED:
        raise ValueError("mss must be confirmed before FVG ownership")
    if mss.confirmation_bar is None or mss.broken_internal_swing is None:
        raise ValueError("confirmed mss must include its bar and broken swing")
    raid = mss.raid_bar
    mss_bar = mss.confirmation_bar
    if decision_at < mss_bar.available_at:
        raise ValueError("decision_at must include the MSS bar close")
    if any(item.symbol != raid.symbol or item.timeframe != "5m" for item in bars):
        raise ValueError("FVG bars must match the raid 5m stream")

    first_event = raid.event_time
    last_event = mss_bar.event_time
    expected_count = int((last_event - first_event).total_seconds() // 300) + 1
    relevant = [
        item
        for item in bars
        if first_event <= item.event_time <= last_event
        and item.available_at <= decision_at
    ]
    if len({item.event_time for item in relevant}) != len(relevant):
        raise ValueError("FVG bar event times must be unique")
    by_event = {item.event_time: item for item in relevant}
    expected = tuple(
        first_event + timedelta(minutes=5 * index)
        for index in range(expected_count)
    )
    missing = tuple(item for item in expected if item not in by_event)
    common = {
        "symbol": raid.symbol,
        "reversal_direction": mss.reversal_direction,
        "raid_bar": raid,
        "mss_bar": mss_bar,
        "decision_at": decision_at,
        "expected_bar_count": expected_count,
    }
    if missing:
        return RaidToMSSFVGObservation(
            **common,
            status=RaidToMSSFVGStatus.DATA_CONTINUITY_UNAVAILABLE,
            missing_bar_count=len(missing),
        )
    if by_event[first_event] != raid or by_event[last_event] != mss_bar:
        raise ValueError("FVG window endpoints must match the owned raid and MSS bars")

    ordered = [by_event[item] for item in expected]
    required_type = (
        FVGType.BULLISH
        if mss.reversal_direction is MarketTrend.BULLISH
        else FVGType.BEARISH
    )
    candidates: list[
        tuple[FairValueGap, tuple[Candlestick, Candlestick, Candlestick]]
    ] = []
    detector = FVGDetector()
    for index in range(len(ordered) - 2):
        source = tuple(ordered[index : index + 3])
        detected = detector.detect_fvgs(list(source), as_of=source[-1].available_at)
        candidates.extend(
            (gap, source) for gap in detected if gap.fvg_type is required_type
        )
    if not candidates:
        return RaidToMSSFVGObservation(
            **common,
            status=RaidToMSSFVGStatus.NO_ELIGIBLE_FVG,
        )
    owned, source = min(
        candidates,
        key=lambda item: (
            item[0].created_at,
            item[1][0].event_time,
            item[0].bottom_price,
            item[0].top_price,
        ),
    )
    return RaidToMSSFVGObservation(
        **common,
        status=RaidToMSSFVGStatus.OWNED,
        directional_candidate_count=len(candidates),
        owned_fvg=owned,
        source_bars=source,
    )


def observe_first_fvg_retrace_rejection(
    bars: Sequence[Candlestick],
    *,
    ownership: RaidToMSSFVGObservation,
    observed_through_event_at: datetime,
    decision_at: datetime,
    maximum_touch_delay_closed_bars: int = 6,
) -> FVGRejectionObservation:
    """Evaluate only the first post-availability retrace of one owned 5m FVG."""
    observed_through_event_at = _utc(
        observed_through_event_at, "observed_through_event_at"
    )
    decision_at = _utc(decision_at, "decision_at")
    if ownership.status is not RaidToMSSFVGStatus.OWNED:
        raise ValueError("ownership must contain an owned FVG")
    if ownership.owned_fvg is None or ownership.source_bars is None:
        raise ValueError("owned FVG observation must include gap and source bars")
    if maximum_touch_delay_closed_bars <= 0:
        raise ValueError("maximum_touch_delay_closed_bars must be positive")

    gap = ownership.owned_fvg
    raid = ownership.raid_bar
    first_event = gap.created_at
    final_event = first_event + timedelta(
        minutes=5 * (maximum_touch_delay_closed_bars - 1)
    )
    if observed_through_event_at < first_event:
        raise ValueError("observation cannot precede the first post-FVG bar")
    if (observed_through_event_at - first_event).total_seconds() % 300:
        raise ValueError("observed_through_event_at must align to the 5m stream")
    if observed_through_event_at > final_event:
        raise ValueError("observation cannot exceed the frozen touch deadline")
    if decision_at < observed_through_event_at + timedelta(minutes=5):
        raise ValueError("decision_at must include the observed closed bar")
    if any(item.symbol != gap.symbol or item.timeframe != "5m" for item in bars):
        raise ValueError("retrace bars must match the owned FVG 5m stream")

    relevant = [
        item
        for item in bars
        if first_event <= item.event_time <= observed_through_event_at
        and item.available_at <= decision_at
    ]
    if len({item.event_time for item in relevant}) != len(relevant):
        raise ValueError("retrace bar event times must be unique")
    by_event = {item.event_time: item for item in relevant}
    observed_count = int(
        (observed_through_event_at - first_event).total_seconds() // 300
    ) + 1
    expected = tuple(
        first_event + timedelta(minutes=5 * index)
        for index in range(observed_count)
    )
    missing = tuple(event_at for event_at in expected if event_at not in by_event)
    common = {
        "symbol": gap.symbol,
        "reversal_direction": ownership.reversal_direction,
        "owned_fvg": gap,
        "raid_bar": raid,
        "decision_at": decision_at,
        "observed_through_event_at": observed_through_event_at,
        "maximum_touch_delay_closed_bars": maximum_touch_delay_closed_bars,
        "observed_bar_count": observed_count,
    }
    if missing:
        return FVGRejectionObservation(
            **common,
            status=FVGRejectionStatus.DATA_CONTINUITY_UNAVAILABLE,
            missing_bar_count=len(missing),
        )
    mss_bar = ownership.mss_bar
    if (
        first_event <= mss_bar.event_time <= observed_through_event_at
        and by_event[mss_bar.event_time] != mss_bar
    ):
        raise ValueError("retrace window must preserve the owned MSS bar")

    for event_at in expected:
        bar = by_event[event_at]
        if ownership.reversal_direction is MarketTrend.BEARISH:
            invalidated = bar.close > raid.high
            fully_mitigated = bar.high >= gap.top_price
            partially_touched = bar.high >= gap.bottom_price
            rejected = bar.close < gap.bottom_price
        else:
            invalidated = bar.close < raid.low
            fully_mitigated = bar.low <= gap.bottom_price
            partially_touched = bar.low <= gap.top_price
            rejected = bar.close > gap.top_price

        if invalidated:
            return FVGRejectionObservation(
                **common,
                status=FVGRejectionStatus.CLOSE_BEYOND_RAID_EXTREME,
                terminal_bar=bar,
            )
        if fully_mitigated:
            return FVGRejectionObservation(
                **common,
                status=FVGRejectionStatus.FVG_FULLY_MITIGATED,
                first_touch_bar=bar,
                terminal_bar=bar,
            )
        if partially_touched:
            return FVGRejectionObservation(
                **common,
                status=(
                    FVGRejectionStatus.REJECTION_CONFIRMED
                    if rejected
                    else FVGRejectionStatus.FIRST_TOUCH_NO_REJECTION
                ),
                first_touch_bar=bar,
                terminal_bar=bar,
            )

    status = (
        FVGRejectionStatus.ENTRY_EXPIRED
        if observed_through_event_at == final_event
        else FVGRejectionStatus.WAITING
    )
    return FVGRejectionObservation(**common, status=status)


def observe_next_contiguous_five_minute_open(
    bars: Sequence[Candlestick],
    *,
    rejection: FVGRejectionObservation,
    decision_at: datetime,
) -> FiveMinuteEntryReferenceObservation:
    """Audit the next contiguous 5m open without exposing its later path."""
    decision_at = _utc(decision_at, "decision_at")
    if rejection.status is not FVGRejectionStatus.REJECTION_CONFIRMED:
        raise ValueError("rejection must be confirmed before entry ownership")
    if rejection.first_touch_bar is None or rejection.terminal_bar is None:
        raise ValueError("confirmed rejection must preserve its terminal touch bar")
    if rejection.first_touch_bar != rejection.terminal_bar:
        raise ValueError("confirmed rejection must terminate on its first touch")

    rejection_bar = rejection.terminal_bar
    expected_event = rejection_bar.available_at
    expected_available = expected_event + timedelta(minutes=5)
    if decision_at < rejection_bar.available_at:
        raise ValueError("decision_at cannot precede rejection availability")
    common = {
        "symbol": rejection.symbol,
        "direction": rejection.reversal_direction,
        "rejection_bar": rejection_bar,
        "decision_at": decision_at,
        "expected_entry_at": expected_event,
        "expected_evidence_available_at": expected_available,
    }
    if decision_at < expected_available:
        return FiveMinuteEntryReferenceObservation(
            **common,
            status=FiveMinuteEntryReferenceStatus.WAITING_FOR_EXACT_BAR_CLOSE,
        )
    if any(
        item.symbol != rejection.symbol or item.timeframe != "5m" for item in bars
    ):
        raise ValueError("entry bars must match the rejection 5m stream")

    exact = [item for item in bars if item.event_time == expected_event]
    if len(exact) > 1:
        raise ValueError("exact entry bar event time must be unique")
    if not exact or exact[0].available_at != expected_available:
        return FiveMinuteEntryReferenceObservation(
            **common,
            status=FiveMinuteEntryReferenceStatus.ENTRY_DATA_UNAVAILABLE,
        )

    bar = exact[0]
    return FiveMinuteEntryReferenceObservation(
        **common,
        status=FiveMinuteEntryReferenceStatus.OWNED,
        reference_entry_at=bar.event_time,
        evidence_available_at=bar.available_at,
        reference_open_price=bar.open,
    )


def observe_structural_stop(
    entry: FiveMinuteEntryReferenceObservation,
    rejection: FVGRejectionObservation,
    instrument_snapshots: Sequence[InstrumentSnapshot],
    *,
    venue: str,
    decision_at: datetime,
) -> StructuralStopObservation:
    """Place one venue-valid adverse tick beyond the owned raid extreme."""
    decision_at = _utc(decision_at, "decision_at")
    if entry.status is not FiveMinuteEntryReferenceStatus.OWNED:
        raise ValueError("entry reference must be owned before stop construction")
    if rejection.status is not FVGRejectionStatus.REJECTION_CONFIRMED:
        raise ValueError("rejection must be confirmed before stop construction")
    if entry.reference_entry_at is None or entry.reference_open_price is None:
        raise ValueError("owned entry reference must preserve time and open price")
    if entry.evidence_available_at is None:
        raise ValueError("owned entry reference must preserve evidence availability")
    if entry.symbol != rejection.symbol or entry.direction is not rejection.reversal_direction:
        raise ValueError("entry and rejection identity must match")
    if entry.rejection_bar != rejection.terminal_bar:
        raise ValueError("entry must preserve the confirmed rejection endpoint")
    if decision_at < entry.evidence_available_at:
        raise ValueError("decision_at cannot precede entry evidence availability")
    if not venue or venue != venue.upper():
        raise ValueError("venue must be non-empty uppercase")
    if any(item.symbol != entry.symbol for item in instrument_snapshots):
        raise ValueError("instrument snapshots must match the entry symbol")
    if len(set(instrument_snapshots)) != len(instrument_snapshots):
        raise ValueError("instrument snapshots must be unique")
    identities = [
        (item.snapshot_at, item.available_at) for item in instrument_snapshots
    ]
    if len(set(identities)) != len(identities):
        raise ValueError("instrument snapshot identities must be unique")

    entry_price = Decimal(str(entry.reference_open_price))
    raid_extreme = Decimal(
        str(
            rejection.raid_bar.low
            if entry.direction is MarketTrend.BULLISH
            else rejection.raid_bar.high
        )
    )
    common = {
        "symbol": entry.symbol,
        "venue": venue,
        "direction": entry.direction,
        "decision_at": decision_at,
        "reference_entry_at": entry.reference_entry_at,
        "reference_entry_price": entry_price,
        "raid_extreme": raid_extreme,
    }
    eligible = [
        item
        for item in instrument_snapshots
        if item.available_at <= entry.reference_entry_at
    ]
    if not eligible:
        return StructuralStopObservation(
            **common,
            status=StructuralStopStatus.TICK_METADATA_UNAVAILABLE,
        )
    snapshot = max(
        eligible,
        key=lambda item: (item.available_at, item.snapshot_at, item.received_at),
    )
    tick = snapshot.tick_size
    chronology_valid = (
        snapshot.snapshot_at <= snapshot.received_at <= snapshot.available_at
    )
    if (
        not chronology_valid
        or not snapshot.eligible
        or snapshot.status != "TRADING"
        or tick is None
    ):
        return StructuralStopObservation(
            **common,
            status=StructuralStopStatus.TICK_METADATA_INVALID,
            tick_size=tick,
            tick_snapshot_at=snapshot.snapshot_at,
            tick_available_at=snapshot.available_at,
        )

    if entry.direction is MarketTrend.BULLISH:
        grid_extreme = (
            raid_extreme / tick
        ).to_integral_value(rounding=ROUND_FLOOR) * tick
        stop = grid_extreme - tick
        distance = entry_price - stop
    elif entry.direction is MarketTrend.BEARISH:
        grid_extreme = (
            raid_extreme / tick
        ).to_integral_value(rounding=ROUND_CEILING) * tick
        stop = grid_extreme + tick
        distance = stop - entry_price
    else:
        raise ValueError("entry direction must be BULLISH or BEARISH")

    metadata = {
        "tick_size": tick,
        "tick_snapshot_at": snapshot.snapshot_at,
        "tick_available_at": snapshot.available_at,
        "stop_price": stop,
        "stop_distance": distance,
    }
    if stop <= 0 or distance <= 0:
        return StructuralStopObservation(
            **common,
            **metadata,
            status=StructuralStopStatus.INVALID_STOP_GEOMETRY,
        )
    return StructuralStopObservation(
        **common,
        **metadata,
        status=StructuralStopStatus.READY,
    )


def observe_causal_target(
    entry: FiveMinuteEntryReferenceObservation,
    stop: StructuralStopObservation,
    external_swings: Sequence[SwingPoint],
    *,
    decision_at: datetime,
) -> CausalTargetObservation:
    """Own the nearest known directional 1H swing, else the nearest 4H swing."""
    decision_at = _utc(decision_at, "decision_at")
    if entry.status is not FiveMinuteEntryReferenceStatus.OWNED:
        raise ValueError("entry reference must be owned before target construction")
    if stop.status is not StructuralStopStatus.READY:
        raise ValueError("structural stop must be ready before target construction")
    if entry.reference_entry_at is None or entry.reference_open_price is None:
        raise ValueError("owned entry reference must preserve time and open price")
    if entry.evidence_available_at is None:
        raise ValueError("owned entry reference must preserve evidence availability")
    entry_price = Decimal(str(entry.reference_open_price))
    if (
        stop.symbol != entry.symbol
        or stop.direction is not entry.direction
        or stop.reference_entry_at != entry.reference_entry_at
        or stop.reference_entry_price != entry_price
    ):
        raise ValueError("entry and structural-stop identity must match")
    if decision_at < max(entry.evidence_available_at, stop.decision_at):
        raise ValueError("decision_at cannot precede causal plan availability")
    if any(item.symbol != entry.symbol for item in external_swings):
        raise ValueError("external swings must match the entry symbol")
    if any(item.timeframe not in {"1h", "4h"} for item in external_swings):
        raise ValueError("external swings must use only 1h or 4h timeframes")
    if len(set(external_swings)) != len(external_swings):
        raise ValueError("external swings must be unique")
    identities = [
        (item.timeframe, item.swing_type, item.event_time, item.bar_index)
        for item in external_swings
    ]
    if len(set(identities)) != len(identities):
        raise ValueError("external swing identities must be unique")

    common = {
        "symbol": entry.symbol,
        "direction": entry.direction,
        "decision_at": decision_at,
        "reference_entry_at": entry.reference_entry_at,
        "reference_entry_price": entry_price,
    }
    required_type = (
        SwingType.SWING_HIGH
        if entry.direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    known = [
        item
        for item in external_swings
        if item.swing_type is required_type
        and item.event_time < entry.reference_entry_at
        and item.confirmed_at <= entry.reference_entry_at
        and (
            Decimal(str(item.price)) > entry_price
            if entry.direction is MarketTrend.BULLISH
            else Decimal(str(item.price)) < entry_price
        )
    ]
    one_hour = [item for item in known if item.timeframe == "1h"]
    pool = one_hour or [item for item in known if item.timeframe == "4h"]
    if not pool:
        return CausalTargetObservation(
            **common,
            status=CausalTargetStatus.NO_CAUSAL_DESTINATION,
        )
    owned = min(
        pool,
        key=lambda item: (
            abs(Decimal(str(item.price)) - entry_price),
            -item.confirmed_at.timestamp(),
            -item.event_time.timestamp(),
            -item.bar_index,
        ),
    )
    return CausalTargetObservation(
        **common,
        status=CausalTargetStatus.OWNED,
        target_swing=owned,
        target_price=Decimal(str(owned.price)),
        target_timeframe=owned.timeframe,
        target_confirmed_at=owned.confirmed_at,
        hierarchy_rank=1 if owned.timeframe == "1h" else 2,
    )


def observe_payoff_geometry_1x(
    entry: FiveMinuteEntryReferenceObservation,
    stop: StructuralStopObservation,
    target: CausalTargetObservation,
    *,
    decision_at: datetime,
) -> PayoffGeometryObservation:
    """Apply frozen 12-bps 1x friction to causal entry/stop/target geometry."""
    decision_at = _utc(decision_at, "decision_at")
    if entry.status is not FiveMinuteEntryReferenceStatus.OWNED:
        raise ValueError("entry reference must be owned before payoff geometry")
    if stop.status is not StructuralStopStatus.READY:
        raise ValueError("structural stop must be ready before payoff geometry")
    if target.status is not CausalTargetStatus.OWNED:
        raise ValueError("causal target must be owned before payoff geometry")
    if entry.reference_entry_at is None or entry.reference_open_price is None:
        raise ValueError("owned entry reference must preserve time and open price")
    if entry.evidence_available_at is None:
        raise ValueError("owned entry reference must preserve evidence availability")
    if stop.stop_price is None or stop.stop_distance is None:
        raise ValueError("structural stop must preserve price and distance")
    if target.target_price is None or target.target_swing is None:
        raise ValueError("stop and target must preserve their prices")

    entry_price = Decimal(str(entry.reference_open_price))
    if (
        stop.symbol != entry.symbol
        or target.symbol != entry.symbol
        or stop.direction is not entry.direction
        or target.direction is not entry.direction
        or stop.reference_entry_at != entry.reference_entry_at
        or target.reference_entry_at != entry.reference_entry_at
        or stop.reference_entry_price != entry_price
        or target.reference_entry_price != entry_price
    ):
        raise ValueError("entry, stop, and target identity must match")
    if decision_at < max(
        entry.evidence_available_at,
        stop.decision_at,
        target.decision_at,
    ):
        raise ValueError("decision_at cannot precede causal geometry availability")

    stop_price = stop.stop_price
    target_price = target.target_price
    if target_price != Decimal(str(target.target_swing.price)):
        raise ValueError("target price must match the owned swing")
    if target.target_timeframe != target.target_swing.timeframe:
        raise ValueError("target timeframe must match the owned swing")
    if entry.direction is MarketTrend.BULLISH:
        raw_risk = entry_price - stop_price
        raw_reward = target_price - entry_price
    elif entry.direction is MarketTrend.BEARISH:
        raw_risk = stop_price - entry_price
        raw_reward = entry_price - target_price
    else:
        raise ValueError("entry direction must be BULLISH or BEARISH")
    if raw_risk != stop.stop_distance:
        raise ValueError("stop distance must match entry-to-stop geometry")
    common = {
        "symbol": entry.symbol,
        "direction": entry.direction,
        "decision_at": decision_at,
        "reference_entry_at": entry.reference_entry_at,
        "entry_price": entry_price,
        "stop_price": stop_price,
        "target_price": target_price,
        "raw_risk": raw_risk,
        "raw_reward": raw_reward,
    }
    if raw_risk <= 0 or raw_reward <= 0:
        return PayoffGeometryObservation(
            **common,
            status=PayoffGeometryStatus.INVALID_PAYOFF_GEOMETRY,
        )

    cost_bps = Decimal("12")
    commission = Decimal("4") / Decimal("10000")
    slippage = Decimal("2") / Decimal("10000")
    minimum = Decimal("1.5")
    if entry.direction is MarketTrend.BULLISH:
        adverse_entry = entry_price * (Decimal("1") + slippage)
        adverse_target = target_price * (Decimal("1") - slippage)
        reward_after_slippage = adverse_target - adverse_entry
    else:
        adverse_entry = entry_price * (Decimal("1") - slippage)
        adverse_target = target_price * (Decimal("1") + slippage)
        reward_after_slippage = adverse_entry - adverse_target
    slippage_amount = raw_reward - reward_after_slippage
    commission_amount = commission * (adverse_entry + adverse_target)
    cost_amount = slippage_amount + commission_amount
    net_reward = reward_after_slippage - commission_amount
    gross_rr = raw_reward / raw_risk
    net_rr = net_reward / raw_risk
    status = (
        PayoffGeometryStatus.ELIGIBLE_REFERENCE_PLAN
        if net_rr >= minimum
        else PayoffGeometryStatus.INSUFFICIENT_NET_ROOM
    )
    return PayoffGeometryObservation(
        **common,
        status=status,
        gross_rr=gross_rr,
        adverse_entry_price=adverse_entry,
        adverse_target_price=adverse_target,
        adverse_slippage_amount=slippage_amount,
        commission_amount=commission_amount,
        one_x_cost_amount=cost_amount,
        net_reward_1x=net_reward,
        net_rr_1x=net_rr,
    )


def observe_payoff_cost_stress(
    payoff: PayoffGeometryObservation,
    *,
    decision_at: datetime,
) -> CostStressObservation:
    """Report 1x/2x/3x friction on one unchanged causal payoff geometry."""
    decision_at = _utc(decision_at, "decision_at")
    if payoff.status is PayoffGeometryStatus.INVALID_PAYOFF_GEOMETRY:
        raise ValueError("valid payoff geometry is required for cost stress")
    if (
        payoff.gross_rr is None
        or payoff.one_x_cost_amount is None
        or payoff.net_reward_1x is None
        or payoff.net_rr_1x is None
    ):
        raise ValueError("payoff geometry must preserve complete 1x metrics")
    if payoff.raw_risk <= 0 or payoff.raw_reward <= 0:
        raise ValueError("payoff geometry must preserve positive risk and reward")
    if (
        payoff.one_x_round_trip_bps != Decimal("12")
        or payoff.commission_bps_per_fill != Decimal("4")
        or payoff.adverse_slippage_bps_per_fill != Decimal("2")
        or payoff.minimum_net_rr_1x != Decimal("1.5")
        or payoff.funding_included
        or payoff.holding_path_read
    ):
        raise ValueError("payoff geometry must preserve the frozen 1x contract")
    if payoff.gross_rr != payoff.raw_reward / payoff.raw_risk:
        raise ValueError("gross R must reconcile with raw reward and risk")
    if decision_at < payoff.decision_at:
        raise ValueError("decision_at cannot precede payoff availability")

    points: list[CostStressPoint] = []
    for multiplier in (1, 2, 3):
        factor = Decimal(multiplier)
        commission_bps = payoff.commission_bps_per_fill * factor
        slippage_bps = payoff.adverse_slippage_bps_per_fill * factor
        commission = commission_bps / Decimal("10000")
        slippage = slippage_bps / Decimal("10000")
        if payoff.direction is MarketTrend.BULLISH:
            adverse_entry = payoff.entry_price * (Decimal("1") + slippage)
            adverse_target = payoff.target_price * (Decimal("1") - slippage)
            reward_after_slippage = adverse_target - adverse_entry
        elif payoff.direction is MarketTrend.BEARISH:
            adverse_entry = payoff.entry_price * (Decimal("1") - slippage)
            adverse_target = payoff.target_price * (Decimal("1") + slippage)
            reward_after_slippage = adverse_entry - adverse_target
        else:
            raise ValueError("payoff direction must be BULLISH or BEARISH")
        slippage_amount = payoff.raw_reward - reward_after_slippage
        commission_amount = commission * (adverse_entry + adverse_target)
        total_cost = slippage_amount + commission_amount
        net_reward = reward_after_slippage - commission_amount
        net_rr = net_reward / payoff.raw_risk
        points.append(
            CostStressPoint(
                multiplier=multiplier,
                commission_bps_per_fill=commission_bps,
                adverse_slippage_bps_per_fill=slippage_bps,
                adverse_entry_price=adverse_entry,
                adverse_target_price=adverse_target,
                adverse_slippage_amount=slippage_amount,
                commission_amount=commission_amount,
                total_cost_amount=total_cost,
                net_reward=net_reward,
                net_rr=net_rr,
                survives_1_5r=net_rr >= payoff.minimum_net_rr_1x,
            )
        )

    if points[0].net_rr != payoff.net_rr_1x:
        raise ValueError("1x stress must reconcile exactly with payoff geometry")
    if not (points[0].net_rr >= points[1].net_rr >= points[2].net_rr):
        raise ValueError("cost stress must erode net R monotonically")
    if not (
        points[0].total_cost_amount
        <= points[1].total_cost_amount
        <= points[2].total_cost_amount
    ):
        raise ValueError("cost stress must increase total cost monotonically")

    return CostStressObservation(
        symbol=payoff.symbol,
        direction=payoff.direction,
        decision_at=decision_at,
        reference_entry_at=payoff.reference_entry_at,
        entry_price=payoff.entry_price,
        stop_price=payoff.stop_price,
        target_price=payoff.target_price,
        raw_risk=payoff.raw_risk,
        raw_reward=payoff.raw_reward,
        gross_rr=payoff.gross_rr,
        one_x_eligibility_status=payoff.status,
        status=CostStressStatus.READY,
        points=(points[0], points[1], points[2]),
    )


def observe_funding_episode_transitions(
    funding_states: Sequence[FundingTailObservation],
    *,
    symbol: str,
    decision_at: datetime,
    resets: Sequence[FundingEpisodeResetObservation] = (),
    terminal_lifecycles: Sequence[CrowdingEpisodeLifecycleObservation] = (),
) -> FundingEpisodeMachineObservation:
    """Own central-to-tail episodes and require settled-central rearming."""
    decision_at = _utc(decision_at, "decision_at")
    if not symbol:
        raise ValueError("symbol must not be empty")

    redelivery_count = 0
    future_ignored = 0
    state_by_event: dict[datetime, FundingTailObservation] = {}
    for item in funding_states:
        if item.symbol != symbol:
            raise ValueError("all funding states must match the requested symbol")
        event_at = _utc(item.event_at, "funding_state.event_at")
        available_at = _utc(item.decision_at, "funding_state.decision_at")
        if available_at < event_at:
            raise ValueError("funding state cannot be available before its event")
        if event_at.second or event_at.microsecond or event_at.minute % 5:
            raise ValueError("funding state event time must align to five minutes")
        existing = state_by_event.get(event_at)
        if existing is not None:
            if existing != item:
                raise ValueError("conflicting funding states share an event time")
            redelivery_count += 1
            continue
        state_by_event[event_at] = item
        if available_at > decision_at:
            future_ignored += 1

    reset_by_settlement: dict[datetime, FundingEpisodeResetObservation] = {}
    for item in resets:
        if item.symbol != symbol:
            raise ValueError("all reset facts must match the requested symbol")
        settlement_at = _utc(item.settlement_at, "reset.settlement_at")
        available_at = _utc(item.available_at, "reset.available_at")
        if (
            not item.complete_settlement
            or item.state is not FundingTailState.CENTRAL
        ):
            raise ValueError("reset requires a complete central settlement")
        if available_at < settlement_at:
            raise ValueError("reset cannot be available before settlement")
        existing = reset_by_settlement.get(settlement_at)
        if existing is not None:
            if existing != item:
                raise ValueError("conflicting reset facts share a settlement time")
            redelivery_count += 1
            continue
        reset_by_settlement[settlement_at] = item
        if available_at > decision_at:
            future_ignored += 1

    terminal_by_key: dict[str, CrowdingEpisodeLifecycleObservation] = {}
    for item in terminal_lifecycles:
        if item.symbol != symbol:
            raise ValueError("all terminal lifecycles must match the requested symbol")
        if not item.terminal or item.terminal_at is None:
            raise ValueError("episode-machine lifecycle inputs must be terminal")
        terminal_at = _utc(item.terminal_at, "lifecycle.terminal_at")
        existing = terminal_by_key.get(item.episode_key)
        if existing is not None:
            if existing != item:
                raise ValueError("conflicting terminal lifecycles share an episode key")
            redelivery_count += 1
            continue
        terminal_by_key[item.episode_key] = item
        if terminal_at > decision_at:
            future_ignored += 1

    timeline: list[tuple[datetime, int, str, object]] = []
    timeline.extend(
        (item.terminal_at, 0, "TERMINAL", item)
        for item in terminal_by_key.values()
        if item.terminal_at is not None and item.terminal_at <= decision_at
    )
    timeline.extend(
        (item.available_at, 1, "RESET", item)
        for item in reset_by_settlement.values()
        if item.available_at <= decision_at
    )
    timeline.extend(
        (item.decision_at, 2, "STATE", item)
        for item in state_by_event.values()
        if item.decision_at <= decision_at
    )
    def timeline_tie_key(item: tuple[datetime, int, str, object]) -> str:
        raw = item[3]
        if isinstance(raw, FundingTailObservation):
            return raw.event_at.isoformat()
        if isinstance(raw, FundingEpisodeResetObservation):
            return raw.settlement_at.isoformat()
        if isinstance(raw, CrowdingEpisodeLifecycleObservation):
            return raw.episode_key
        raise TypeError("unsupported funding episode timeline item")

    timeline.sort(key=lambda item: (item[0], item[1], timeline_tie_key(item)))

    starts: list[FundingEpisodeStartObservation] = []
    terminations: list[FundingEpisodeTerminationObservation] = []
    active: FundingEpisodeStartObservation | None = None
    central_reference: datetime | None = None
    reset_armed = False
    last_terminal_at: datetime | None = None
    last_reset_available_at: datetime | None = None
    last_state_event_at: datetime | None = None
    suppressed_tail_count = 0
    unavailable_count = 0
    continuity_break_count = 0

    def terminate_active(
        terminal_at: datetime,
        reason: FundingEpisodeTerminationReason,
        lifecycle_status: CrowdingEpisodeLifecycleStatus | None = None,
    ) -> None:
        nonlocal active, central_reference, last_terminal_at, reset_armed
        if active is None:
            raise ValueError("cannot terminate an absent funding episode")
        terminations.append(
            FundingEpisodeTerminationObservation(
                episode_key=active.episode_key,
                symbol=symbol,
                terminal_at=terminal_at,
                reason=reason,
                lifecycle_status=lifecycle_status,
            )
        )
        active = None
        central_reference = None
        reset_armed = False
        last_terminal_at = terminal_at

    def expire_active_through(boundary: datetime) -> None:
        if active is not None and active.episode_expires_at <= boundary:
            terminate_active(
                active.episode_expires_at,
                FundingEpisodeTerminationReason.MAXIMUM_24H_EPISODE_EXPIRED,
                CrowdingEpisodeLifecycleStatus.FUNDING_EPISODE_EXPIRED_OR_RESET,
            )

    for occurred_at, _, kind, raw_item in timeline:
        occurred_at = _utc(occurred_at, "timeline.occurred_at")
        expire_active_through(occurred_at)
        if kind == "TERMINAL":
            item = raw_item
            assert isinstance(item, CrowdingEpisodeLifecycleObservation)
            matching = next(
                (
                    known
                    for known in terminations
                    if known.episode_key == item.episode_key
                    and known.terminal_at == occurred_at
                ),
                None,
            )
            if matching is not None:
                continue
            if active is None or active.episode_key != item.episode_key:
                raise ValueError("terminal lifecycle does not match the active episode")
            if item.episode_start != active:
                raise ValueError("terminal lifecycle rewrites the canonical episode start")
            terminate_active(
                occurred_at,
                FundingEpisodeTerminationReason.LIFECYCLE_TERMINAL,
                item.status,
            )
            continue
        if kind == "RESET":
            item = raw_item
            assert isinstance(item, FundingEpisodeResetObservation)
            if active is not None:
                terminate_active(
                    occurred_at,
                    FundingEpisodeTerminationReason.CENTRAL_SETTLEMENT_RESET,
                    CrowdingEpisodeLifecycleStatus.FUNDING_EPISODE_EXPIRED_OR_RESET,
                )
                central_reference = item.settlement_at
                reset_armed = True
            elif last_terminal_at is None or occurred_at > last_terminal_at:
                central_reference = item.settlement_at
                reset_armed = True
            last_reset_available_at = occurred_at
            continue

        item = raw_item
        assert isinstance(item, FundingTailObservation)
        if last_state_event_at is not None and item.event_at <= last_state_event_at:
            continuity_break_count += 1
            unavailable_count += 1
            central_reference = None
            continue
        if last_state_event_at is not None:
            delta = item.event_at - last_state_event_at
            if delta != timedelta(minutes=5):
                continuity_break_count += 1
                reset_bridge = (
                    reset_armed
                    and central_reference is not None
                    and item.event_at - central_reference
                    in (timedelta(0), timedelta(minutes=5))
                )
                if not reset_bridge:
                    central_reference = None
        last_state_event_at = item.event_at
        if item.status is not FundingTailStatus.READY or item.state is None:
            unavailable_count += 1
            central_reference = None
            continue
        if item.state is FundingTailState.CENTRAL:
            if active is None and (not starts or reset_armed):
                central_reference = item.event_at
            continue

        if active is not None:
            suppressed_tail_count += 1
            continue
        can_start = (
            central_reference is not None
            and item.event_at - central_reference
            in (timedelta(0), timedelta(minutes=5))
            and (last_terminal_at is None or reset_armed)
        )
        if not can_start:
            suppressed_tail_count += 1
            continue
        squeeze_direction = (
            MarketTrend.BEARISH
            if item.state is FundingTailState.LOWER_TAIL
            else MarketTrend.BULLISH
        )
        episode_key = f"{symbol}|{item.event_at.isoformat()}|{item.state.value}"
        active = FundingEpisodeStartObservation(
            episode_key=episode_key,
            symbol=symbol,
            episode_started_at=item.event_at,
            available_at=item.decision_at,
            episode_expires_at=item.event_at + timedelta(hours=24),
            tail_state=item.state,
            prior_state=FundingTailState.CENTRAL,
            squeeze_direction=squeeze_direction,
            funding_tail=item,
        )
        starts.append(active)
        central_reference = None
        reset_armed = False

    expire_active_through(decision_at)
    known_episode_keys = {item.episode_key for item in starts}
    if any(
        item.terminal_at is not None
        and item.terminal_at <= decision_at
        and item.episode_key not in known_episode_keys
        for item in terminal_by_key.values()
    ):
        raise ValueError("terminal lifecycle references an unknown funding episode")

    if active is not None:
        status = FundingEpisodeMachineStatus.EPISODE_ACTIVE
    elif central_reference is not None and (not starts or reset_armed):
        status = FundingEpisodeMachineStatus.ARMED_FOR_TAIL
    elif last_terminal_at is not None:
        status = FundingEpisodeMachineStatus.AWAITING_SETTLED_CENTRAL_RESET
    else:
        status = FundingEpisodeMachineStatus.AWAITING_INITIAL_CENTRAL
    return FundingEpisodeMachineObservation(
        symbol=symbol,
        decision_at=decision_at,
        status=status,
        episode_starts=tuple(starts),
        terminations=tuple(terminations),
        active_episode=active,
        central_reference_event_at=central_reference,
        last_terminal_at=last_terminal_at,
        last_reset_available_at=last_reset_available_at,
        suppressed_tail_observation_count=suppressed_tail_count,
        unavailable_observation_count=unavailable_count,
        continuity_break_count=continuity_break_count,
        exact_redelivery_count=redelivery_count,
        future_suffix_ignored_count=future_ignored,
    )


def assemble_crowding_episode_lifecycle(
    *,
    episode_start: FundingEpisodeStartObservation,
    oi_buildup: OIBuildupObservation,
    decision_at: datetime,
    funding_reset: FundingEpisodeResetObservation | None = None,
    raid: FirstSwingRaidObservation | None = None,
    participation: Sequence[QuoteVolumeParticipationObservation] = (),
    mss: PostRaidMSSObservation | None = None,
    fvg: RaidToMSSFVGObservation | None = None,
    rejection: FVGRejectionObservation | None = None,
    entry: FiveMinuteEntryReferenceObservation | None = None,
    stop: StructuralStopObservation | None = None,
    target: CausalTargetObservation | None = None,
    payoff: PayoffGeometryObservation | None = None,
    cost_stress: CostStressObservation | None = None,
) -> CrowdingEpisodeLifecycleObservation:
    """Bind one causal crowding episode without reading outcomes or creating orders."""
    decision_at = _utc(decision_at, "decision_at")
    funding_tail = episode_start.funding_tail
    episode_started_at = _utc(
        episode_start.episode_started_at, "episode_start.episode_started_at"
    )
    episode_available_at = _utc(
        episode_start.available_at, "episode_start.available_at"
    )
    episode_expires_at = _utc(
        episode_start.episode_expires_at, "episode_start.episode_expires_at"
    )
    prior_funding_state = episode_start.prior_state
    squeeze_direction = episode_start.squeeze_direction
    if funding_reset is not None:
        reset_settlement_at = _utc(
            funding_reset.settlement_at, "funding_reset.settlement_at"
        )
        reset_available_at = _utc(
            funding_reset.available_at, "funding_reset.available_at"
        )
        if funding_reset.symbol != funding_tail.symbol:
            raise ValueError("funding reset must match the episode symbol")
        if (
            not funding_reset.complete_settlement
            or funding_reset.state is not FundingTailState.CENTRAL
        ):
            raise ValueError("funding reset requires a complete central settlement")
        if reset_available_at < reset_settlement_at:
            raise ValueError("funding reset cannot be available before settlement")
        if reset_available_at < episode_started_at:
            raise ValueError("funding reset cannot precede episode start")
    if decision_at < episode_started_at:
        raise ValueError("decision_at cannot precede episode start")
    if decision_at < episode_available_at:
        raise ValueError("decision_at cannot precede episode availability")
    if prior_funding_state is not FundingTailState.CENTRAL:
        raise ValueError("episode start requires an explicit central-to-tail transition")
    if not isinstance(squeeze_direction, MarketTrend):
        raise TypeError("squeeze_direction must be a MarketTrend")
    if squeeze_direction is MarketTrend.NEUTRAL:
        raise ValueError("squeeze_direction must be BULLISH or BEARISH")
    if funding_tail.status is not FundingTailStatus.READY or funding_tail.state not in (
        FundingTailState.LOWER_TAIL,
        FundingTailState.UPPER_TAIL,
    ):
        raise ValueError("episode start requires a ready funding-tail transition")
    expected_squeeze = (
        MarketTrend.BEARISH
        if funding_tail.state is FundingTailState.LOWER_TAIL
        else MarketTrend.BULLISH
    )
    if squeeze_direction is not expected_squeeze:
        raise ValueError("squeeze direction conflicts with the funding tail")
    reversal_direction = (
        MarketTrend.BULLISH
        if squeeze_direction is MarketTrend.BEARISH
        else MarketTrend.BEARISH
    )
    symbol = funding_tail.symbol
    episode_key = episode_start.episode_key
    expected_episode_key = (
        f"{symbol}|{episode_started_at.isoformat()}|{funding_tail.state.value}"
    )
    if episode_key != expected_episode_key:
        raise ValueError("episode start key does not reconcile")
    if (
        episode_start.symbol != symbol
        or episode_start.tail_state is not funding_tail.state
        or funding_tail.event_at != episode_started_at
        or funding_tail.decision_at != episode_available_at
        or episode_expires_at != episode_started_at + timedelta(hours=24)
    ):
        raise ValueError("episode start must preserve its canonical funding transition")

    observations = [
        oi_buildup,
        raid,
        *participation,
        mss,
        fvg,
        rejection,
        entry,
        stop,
        target,
        payoff,
        cost_stress,
    ]
    for item in (value for value in observations if value is not None):
        if item.symbol != symbol:
            raise ValueError("all episode observations must share one symbol")
        item_decision_at = _utc(item.decision_at, "component.decision_at")
        if item_decision_at > decision_at:
            raise ValueError("future component evidence cannot enter the episode")
    funding_terminal_boundaries = [
        boundary
        for boundary in (
            episode_expires_at if episode_expires_at <= decision_at else None,
            (
                reset_available_at
                if funding_reset is not None and reset_available_at <= decision_at
                else None
            ),
        )
        if boundary is not None
    ]
    if funding_terminal_boundaries:
        first_funding_terminal = min(funding_terminal_boundaries)
        if any(
            _utc(item.decision_at, "component.decision_at")
            > first_funding_terminal
            for item in (value for value in observations if value is not None)
        ):
            raise ValueError("component evidence cannot postdate funding terminality")
    if oi_buildup.event_at < episode_started_at:
        raise ValueError("OI observation cannot precede episode start")
    if oi_buildup.status is OIBuildupStatus.READY and oi_buildup.qualifies is None:
        raise ValueError("ready OI observation must declare qualification")

    if raid is not None and raid.episode_started_at != episode_started_at:
        raise ValueError("raid must preserve the funding episode start")
    if raid is not None and (
        oi_buildup.status is not OIBuildupStatus.READY
        or oi_buildup.qualifies is not True
    ):
        raise ValueError("raid evidence requires qualifying contract-OI buildup")
    if raid is not None:
        expected_target_type = (
            SwingType.SWING_HIGH
            if squeeze_direction is MarketTrend.BULLISH
            else SwingType.SWING_LOW
        )
        if (
            raid.target.swing_type is not expected_target_type
            or raid.target.confirmed_at > episode_started_at
        ):
            raise ValueError("raid target conflicts with the causal episode")
        if raid.status in (
            FirstSwingRaidStatus.RAID_RECLAIMED,
            FirstSwingRaidStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED,
        ) and raid.first_trade_through_bar is None:
            raise ValueError("terminal raid evidence must preserve its first attempt")
    if mss is not None:
        if raid is None or raid.status is not FirstSwingRaidStatus.RAID_RECLAIMED:
            raise ValueError("MSS evidence requires the owned reclaimed raid")
        if mss.raid_bar != raid.first_trade_through_bar:
            raise ValueError("MSS must preserve the owned raid bar")
        if mss.squeeze_direction is not squeeze_direction:
            raise ValueError("MSS squeeze direction conflicts with the episode")
    participation_tuple = tuple(participation)
    if len({item.event_at for item in participation_tuple}) != len(
        participation_tuple
    ):
        raise ValueError("participation event times must be unique")
    if participation_tuple and (mss is None or raid is None):
        raise ValueError("participation evidence requires raid and MSS context")
    if participation_tuple and mss is not None and raid is not None:
        if any(
            item.event_at < raid.first_trade_through_bar.event_time
            or item.event_at > mss.observed_through_event_at
            for item in participation_tuple
        ):
            raise ValueError("participation must stay inside the raid-to-MSS window")
    participation_ready = bool(participation_tuple) and all(
        item.status is QuoteVolumeParticipationStatus.READY
        for item in participation_tuple
    )
    if any(
        item.status is QuoteVolumeParticipationStatus.READY
        and item.qualifies is None
        for item in participation_tuple
    ):
        raise ValueError("ready participation observations must declare qualification")
    participation_qualifies = participation_ready and any(
        item.qualifies is True for item in participation_tuple
    )
    if fvg is not None:
        if mss is None or mss.status is not PostRaidMSSStatus.CONFIRMED:
            raise ValueError("FVG evidence requires confirmed MSS")
        if not participation_qualifies:
            raise ValueError("FVG evidence requires confirmed raid-to-MSS participation")
        if fvg.raid_bar != mss.raid_bar or fvg.mss_bar != mss.confirmation_bar:
            raise ValueError("FVG must preserve the owned raid-to-MSS window")
        if fvg.reversal_direction is not reversal_direction:
            raise ValueError("FVG direction conflicts with the episode")
    if rejection is not None:
        if fvg is None or fvg.status is not RaidToMSSFVGStatus.OWNED:
            raise ValueError("rejection evidence requires an owned FVG")
        if rejection.owned_fvg != fvg.owned_fvg or rejection.raid_bar != fvg.raid_bar:
            raise ValueError("rejection must preserve the owned FVG and raid")
    if entry is not None:
        if rejection is None or rejection.status is not FVGRejectionStatus.REJECTION_CONFIRMED:
            raise ValueError("entry evidence requires confirmed rejection")
        if entry.rejection_bar != rejection.terminal_bar:
            raise ValueError("entry must preserve the confirmed rejection bar")
    if stop is not None or target is not None:
        if entry is None or entry.status is not FiveMinuteEntryReferenceStatus.OWNED:
            raise ValueError("stop and target evidence require an owned entry")
    if stop is not None and (
        stop.reference_entry_at != entry.reference_entry_at
        or stop.direction is not reversal_direction
    ):
        raise ValueError("stop conflicts with the episode entry")
    if target is not None and (
        target.reference_entry_at != entry.reference_entry_at
        or target.direction is not reversal_direction
    ):
        raise ValueError("target conflicts with the episode entry")
    if target is not None and (
        stop is None or stop.status is not StructuralStopStatus.READY
    ):
        raise ValueError("target evidence requires a ready structural stop")
    if payoff is not None:
        if stop is None or stop.status is not StructuralStopStatus.READY:
            raise ValueError("payoff requires a ready structural stop")
        if target is None or target.status is not CausalTargetStatus.OWNED:
            raise ValueError("payoff requires an owned causal target")
        if (
            payoff.reference_entry_at != entry.reference_entry_at
            or payoff.stop_price != stop.stop_price
            or payoff.target_price != target.target_price
            or payoff.direction is not reversal_direction
        ):
            raise ValueError("payoff must preserve entry, stop, target, and direction")
    if cost_stress is not None:
        if payoff is None or payoff.status is PayoffGeometryStatus.INVALID_PAYOFF_GEOMETRY:
            raise ValueError("cost stress requires complete payoff geometry")
        if (
            cost_stress.reference_entry_at != payoff.reference_entry_at
            or cost_stress.entry_price != payoff.entry_price
            or cost_stress.stop_price != payoff.stop_price
            or cost_stress.target_price != payoff.target_price
            or cost_stress.one_x_eligibility_status is not payoff.status
        ):
            raise ValueError("cost stress must preserve the payoff geometry")
    if payoff is not None and payoff.status is not PayoffGeometryStatus.INVALID_PAYOFF_GEOMETRY:
        if cost_stress is None:
            raise ValueError("complete payoff geometry requires 1x/2x/3x cost stress")

    candidates: list[tuple[datetime, CrowdingEpisodeLifecycleStatus, str, str]] = []

    def terminal_candidate(
        occurred_at: datetime,
        status: CrowdingEpisodeLifecycleStatus,
        stage: str,
        reason: str,
    ) -> None:
        candidates.append((_utc(occurred_at, "terminal_at"), status, stage, reason))

    data_failures: list[tuple[datetime, str]] = []
    if oi_buildup.status is not OIBuildupStatus.READY:
        data_failures.append((oi_buildup.decision_at, oi_buildup.status.value))
    if raid is not None and raid.status is FirstSwingRaidStatus.DATA_CONTINUITY_UNAVAILABLE:
        data_failures.append((raid.decision_at, raid.status.value))
    if mss is not None and mss.status is PostRaidMSSStatus.DATA_CONTINUITY_UNAVAILABLE:
        data_failures.append((mss.decision_at, mss.status.value))
    for item in participation_tuple:
        if item.status is not QuoteVolumeParticipationStatus.READY:
            data_failures.append((item.decision_at, item.status.value))
    if fvg is not None and fvg.status is RaidToMSSFVGStatus.DATA_CONTINUITY_UNAVAILABLE:
        data_failures.append((fvg.decision_at, fvg.status.value))
    if rejection is not None and rejection.status is FVGRejectionStatus.DATA_CONTINUITY_UNAVAILABLE:
        data_failures.append((rejection.decision_at, rejection.status.value))
    if stop is not None and stop.status is not StructuralStopStatus.READY:
        data_failures.append((stop.decision_at, stop.status.value))
    if payoff is not None and payoff.status is PayoffGeometryStatus.INVALID_PAYOFF_GEOMETRY:
        data_failures.append((payoff.decision_at, payoff.status.value))
    for occurred_at, reason in data_failures:
        terminal_candidate(
            occurred_at,
            CrowdingEpisodeLifecycleStatus.REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT,
            "DATA",
            reason,
        )
    if funding_reset is not None and reset_available_at <= decision_at:
        terminal_candidate(
            reset_available_at,
            CrowdingEpisodeLifecycleStatus.FUNDING_EPISODE_EXPIRED_OR_RESET,
            "FUNDING_EPISODE",
            "CENTRAL_BAND_RESET",
        )
    if episode_expires_at <= decision_at:
        terminal_candidate(
            episode_expires_at,
            CrowdingEpisodeLifecycleStatus.FUNDING_EPISODE_EXPIRED_OR_RESET,
            "FUNDING_EPISODE",
            "MAXIMUM_24H_EPISODE_EXPIRED",
        )
    if raid is not None and raid.status is FirstSwingRaidStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED:
        terminal_candidate(
            raid.decision_at,
            CrowdingEpisodeLifecycleStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED,
            "RAID",
            raid.status.value,
        )
    if mss is not None and mss.status in (
        PostRaidMSSStatus.EXPIRED,
        PostRaidMSSStatus.INTERNAL_SWING_UNAVAILABLE,
    ):
        terminal_candidate(
            mss.decision_at,
            CrowdingEpisodeLifecycleStatus.MSS_EXPIRED,
            "MSS",
            mss.status.value,
        )
    if mss is not None and mss.status is PostRaidMSSStatus.CONFIRMED:
        if participation_tuple and participation_ready and not participation_qualifies:
            terminal_candidate(
                max(item.decision_at for item in participation_tuple),
                CrowdingEpisodeLifecycleStatus.PARTICIPATION_NOT_CONFIRMED,
                "PARTICIPATION",
                "NO_RAID_TO_MSS_BAR_AT_OR_ABOVE_PAST_ONLY_90TH_PERCENTILE",
            )
        elif not participation_tuple:
            terminal_candidate(
                mss.decision_at,
                CrowdingEpisodeLifecycleStatus.REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT,
                "PARTICIPATION",
                "RAID_TO_MSS_PARTICIPATION_MISSING",
            )
    if fvg is not None and fvg.status is RaidToMSSFVGStatus.NO_ELIGIBLE_FVG:
        terminal_candidate(
            fvg.decision_at,
            CrowdingEpisodeLifecycleStatus.NO_ELIGIBLE_FVG,
            "FVG",
            fvg.status.value,
        )
    if rejection is not None:
        rejection_statuses = {
            FVGRejectionStatus.CLOSE_BEYOND_RAID_EXTREME: CrowdingEpisodeLifecycleStatus.CLOSE_BEYOND_RAID_EXTREME,
            FVGRejectionStatus.FVG_FULLY_MITIGATED: CrowdingEpisodeLifecycleStatus.FVG_FULLY_MITIGATED,
            FVGRejectionStatus.FIRST_TOUCH_NO_REJECTION: CrowdingEpisodeLifecycleStatus.FIRST_TOUCH_NO_REJECTION,
            FVGRejectionStatus.ENTRY_EXPIRED: CrowdingEpisodeLifecycleStatus.ENTRY_EXPIRED_OR_MISSING_CONTIGUOUS_BAR,
        }
        lifecycle_status = rejection_statuses.get(rejection.status)
        if lifecycle_status is not None:
            terminal_candidate(
                rejection.decision_at,
                lifecycle_status,
                "FVG_RETRACE",
                rejection.status.value,
            )
    if entry is not None and entry.status is FiveMinuteEntryReferenceStatus.ENTRY_DATA_UNAVAILABLE:
        terminal_candidate(
            entry.decision_at,
            CrowdingEpisodeLifecycleStatus.ENTRY_EXPIRED_OR_MISSING_CONTIGUOUS_BAR,
            "ENTRY",
            entry.status.value,
        )
    if target is not None and target.status is CausalTargetStatus.NO_CAUSAL_DESTINATION:
        terminal_candidate(
            target.decision_at,
            CrowdingEpisodeLifecycleStatus.NO_CAUSAL_DESTINATION,
            "TARGET",
            target.status.value,
        )
    if payoff is not None and payoff.status is PayoffGeometryStatus.INSUFFICIENT_NET_ROOM:
        terminal_candidate(
            payoff.decision_at,
            CrowdingEpisodeLifecycleStatus.INSUFFICIENT_NET_ROOM,
            "PAYOFF",
            payoff.status.value,
        )
    if payoff is not None and payoff.status is PayoffGeometryStatus.ELIGIBLE_REFERENCE_PLAN:
        terminal_candidate(
            payoff.decision_at,
            CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN,
            "PAYOFF",
            payoff.status.value,
        )

    precedence = {
        status: rank for rank, status in enumerate(_EPISODE_TERMINAL_PRECEDENCE)
    }
    if candidates:
        terminal_at, status, stage, reason = min(
            candidates,
            key=lambda item: (item[0], precedence[item[1]], item[3]),
        )
        terminal = True
    else:
        status = CrowdingEpisodeLifecycleStatus.ACTIVE
        terminal = False
        terminal_at = None
        reason = "AWAITING_CAUSAL_TERMINAL_STATE"
        if entry is not None:
            stage = "ENTRY"
        elif rejection is not None:
            stage = "FVG_RETRACE"
        elif fvg is not None:
            stage = "FVG"
        elif mss is not None:
            stage = "MSS"
        elif raid is not None:
            stage = "RAID"
        elif oi_buildup.qualifies:
            stage = "OI_BUILDUP"
        else:
            stage = "FUNDING_EPISODE"

    reference_plan_count = int(
        status is CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN
    )
    return CrowdingEpisodeLifecycleObservation(
        episode_key=episode_key,
        symbol=symbol,
        episode_started_at=episode_started_at,
        episode_expires_at=episode_expires_at,
        prior_funding_state=prior_funding_state,
        squeeze_direction=squeeze_direction,
        reversal_direction=reversal_direction,
        decision_at=decision_at,
        status=status,
        stage=stage,
        terminal=terminal,
        terminal_at=terminal_at,
        reason_code=reason,
        episode_start=episode_start,
        funding_tail=funding_tail,
        oi_buildup=oi_buildup,
        funding_reset=funding_reset,
        raid=raid,
        participation=participation_tuple,
        mss=mss,
        fvg=fvg,
        rejection=rejection,
        entry=entry,
        stop=stop,
        target=target,
        payoff=payoff,
        cost_stress=cost_stress,
        reference_plan_count=reference_plan_count,
    )


def deduplicate_crowding_episode_lifecycles(
    observations: Sequence[CrowdingEpisodeLifecycleObservation],
) -> tuple[CrowdingEpisodeLifecycleObservation, ...]:
    """Collapse exact redelivery and fail closed on conflicting episode facts."""
    by_key: dict[str, CrowdingEpisodeLifecycleObservation] = {}
    for item in observations:
        if not item.terminal:
            raise ValueError("only terminal episode records can be deduplicated")
        if item.reference_plan_count not in (0, 1):
            raise ValueError("one episode can contain at most one reference plan")
        existing = by_key.get(item.episode_key)
        if existing is None:
            by_key[item.episode_key] = item
        elif existing != item:
            raise ValueError("conflicting lifecycle observations share an episode key")
    ordered = sorted(
        by_key.values(),
        key=lambda item: (item.episode_started_at, item.symbol, item.episode_key),
    )
    if sum(item.reference_plan_count for item in ordered) > len(ordered):
        raise ValueError("deduplicated episodes cannot emit multiple plans per episode")
    return tuple(ordered)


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
            event_at=premium.event_at,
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
            event_at=premium.event_at,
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
                event_at=premium.event_at,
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
            event_at=premium.event_at,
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
        event_at=premium.event_at,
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


def observe_settled_funding_resets(
    settlements: Sequence[FundingSettlement],
    *,
    symbol: str,
    decision_at: datetime,
    normalized_baseline_count: int = 90,
    lower_percentile: Decimal = Decimal("0.05"),
    upper_percentile: Decimal = Decimal("0.95"),
) -> tuple[FundingEpisodeResetObservation, ...]:
    """Classify complete settled central-band facts using a past-only baseline."""
    decision_at = _utc(decision_at, "decision_at")
    if normalized_baseline_count <= 0:
        raise ValueError("normalized_baseline_count must be positive")
    if any(item.symbol != symbol for item in settlements):
        raise ValueError("all funding facts must match the requested symbol")
    eligible = sorted(
        (
            item
            for item in settlements
            if item.event_at <= decision_at and item.available_at <= decision_at
        ),
        key=lambda item: item.event_at,
    )
    if len({item.event_at for item in eligible}) != len(eligible):
        raise ValueError("funding settlement event times must be unique")

    required_prior = normalized_baseline_count + 1
    resets: list[FundingEpisodeResetObservation] = []
    for index in range(required_prior, len(eligible)):
        current = eligible[index]
        prior = eligible[index - required_prior : index]
        if any(item.available_at > current.available_at for item in prior):
            continue
        normalized: list[Decimal] = []
        valid = True
        for previous, settled in zip(prior, prior[1:]):
            hours = Decimal(str((settled.event_at - previous.event_at).total_seconds())) / Decimal(3600)
            if hours <= 0:
                valid = False
                break
            normalized.append(settled.funding_rate / hours)
        current_hours = Decimal(
            str((current.event_at - prior[-1].event_at).total_seconds())
        ) / Decimal(3600)
        if not valid or current_hours <= 0:
            continue
        lower = empirical_nearest_rank(normalized, lower_percentile)
        upper = empirical_nearest_rank(normalized, upper_percentile)
        current_rate = current.funding_rate / current_hours
        if lower < current_rate < upper:
            resets.append(
                FundingEpisodeResetObservation(
                    symbol=symbol,
                    settlement_at=current.event_at,
                    available_at=current.available_at,
                    state=FundingTailState.CENTRAL,
                )
            )
    return tuple(resets)
