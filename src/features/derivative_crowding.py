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
