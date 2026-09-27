"""Pure cutoff-bound orchestration for one derivative-crowding symbol.

The module composes the frozen EXP-0042 measurement primitives.  It owns no
database, exchange, order, outcome, or strategy-decision authority.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Protocol, Sequence

from core.domain import Candlestick
from data.aggregation import TimeframeAggregator
from data.derivative_observations import (
    FundingSettlement,
    InstrumentSnapshot,
    OpenInterest5m,
    PerpetualKline5m,
    PremiumSnapshot,
)
from engine.structure.swings import SwingDetector
from features.derivative_crowding import (
    CausalTargetStatus,
    CrowdingEpisodeLifecycleObservation,
    FVGRejectionStatus,
    FirstSwingRaidStatus,
    FiveMinuteEntryReferenceStatus,
    FundingEpisodeMachineObservation,
    FundingEpisodeResetObservation,
    FundingEpisodeTerminationReason,
    FundingTailObservation,
    OIBuildupStatus,
    PayoffGeometryStatus,
    PostRaidMSSStatus,
    QuoteVolumeParticipationObservation,
    QuoteVolumeParticipationStatus,
    RaidToMSSFVGStatus,
    StructuralStopStatus,
    assemble_crowding_episode_lifecycle,
    observe_causal_target,
    observe_earliest_raid_to_mss_fvg,
    observe_first_five_minute_swing_raid,
    observe_first_fvg_retrace_rejection,
    observe_funding_episode_transitions,
    observe_funding_tail,
    observe_settled_funding_resets,
    observe_next_contiguous_five_minute_open,
    observe_oi_buildup,
    observe_payoff_cost_stress,
    observe_payoff_geometry_1x,
    observe_post_raid_mss,
    observe_quote_volume_participation,
    observe_structural_stop,
    select_nearest_confirmed_four_hour_swing,
)


VENUE = "BINANCE_USDM"


class DerivativesSnapshot(Protocol):
    """Structural port implemented by the immutable sidecar projection."""

    cutoff_at: datetime
    cohort: tuple[str, ...]
    klines: Sequence[PerpetualKline5m]
    open_interest: Sequence[OpenInterest5m]
    premiums: Sequence[PremiumSnapshot]
    funding: Sequence[FundingSettlement]
    instruments: Sequence[InstrumentSnapshot]


def _utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _candle(item: PerpetualKline5m) -> Candlestick:
    return Candlestick(
        symbol=item.symbol,
        timeframe="5m",
        event_time=item.event_at,
        available_at=item.available_at,
        open=float(item.open),
        high=float(item.high),
        low=float(item.low),
        close=float(item.close),
        volume=float(item.base_volume),
    )


def _contiguous_segments(
    bars: Sequence[Candlestick], *, interval: timedelta
) -> tuple[tuple[Candlestick, ...], ...]:
    segments: list[list[Candlestick]] = []
    for item in sorted(bars, key=lambda bar: bar.event_time):
        if not segments or item.event_time - segments[-1][-1].event_time != interval:
            segments.append([item])
        else:
            segments[-1].append(item)
    return tuple(tuple(segment) for segment in segments)


def _detect_swings(bars: Sequence[Candlestick], *, interval: timedelta):
    detector = SwingDetector()
    return tuple(
        swing
        for segment in _contiguous_segments(bars, interval=interval)
        for swing in detector.detect_swings(list(segment))
    )


@dataclass(frozen=True, slots=True)
class OneSymbolCrowdingOrchestration:
    """Auditable result of one pure, observation-only symbol projection."""

    symbol: str
    cutoff_at: datetime
    funding_states: tuple[FundingTailObservation, ...]
    funding_resets: tuple[FundingEpisodeResetObservation, ...]
    episode_machine: FundingEpisodeMachineObservation
    lifecycles: tuple[CrowdingEpisodeLifecycleObservation, ...]
    five_minute_bar_count: int
    one_hour_swing_count: int
    four_hour_swing_count: int
    observation_only: bool = True

    @property
    def terminal_lifecycles(self) -> tuple[CrowdingEpisodeLifecycleObservation, ...]:
        return tuple(item for item in self.lifecycles if item.terminal)

    @property
    def active_lifecycles(self) -> tuple[CrowdingEpisodeLifecycleObservation, ...]:
        return tuple(item for item in self.lifecycles if not item.terminal)


def _first_raid_terminal(
    bars: tuple[Candlestick, ...],
    *,
    target,
    episode_started_at: datetime,
    latest_event_at: datetime,
):
    result = None
    for bar in bars:
        if bar.event_time < episode_started_at or bar.event_time > latest_event_at:
            continue
        result = observe_first_five_minute_swing_raid(
            bars,
            target=target,
            episode_started_at=episode_started_at,
            observed_through_event_at=bar.event_time,
            decision_at=bar.available_at,
        )
        if result.status is not FirstSwingRaidStatus.NO_TRADE_THROUGH:
            return result
    return result


def _first_mss_terminal(bars, internal_swings, *, raid, squeeze_direction, cutoff_at):
    last_event = min(
        raid.event_time + timedelta(minutes=30),
        max((item.event_time for item in bars if item.available_at <= cutoff_at), default=raid.event_time),
    )
    result = None
    event_at = raid.event_time + timedelta(minutes=5)
    while event_at <= last_event:
        decision_at = event_at + timedelta(minutes=5)
        result = observe_post_raid_mss(
            bars,
            internal_swings,
            raid_bar=raid,
            squeeze_direction=squeeze_direction,
            observed_through_event_at=event_at,
            decision_at=decision_at,
        )
        if result.status is not PostRaidMSSStatus.WAITING:
            return result
        event_at += timedelta(minutes=5)
    return result


def _first_retrace_terminal(bars, *, ownership, cutoff_at):
    first_event = ownership.owned_fvg.created_at
    final_event = first_event + timedelta(minutes=25)
    latest = min(
        final_event,
        max(
            (item.event_time for item in bars if item.available_at <= cutoff_at),
            default=first_event - timedelta(minutes=5),
        ),
    )
    result = None
    event_at = first_event
    while event_at <= latest:
        result = observe_first_fvg_retrace_rejection(
            bars,
            ownership=ownership,
            observed_through_event_at=event_at,
            decision_at=event_at + timedelta(minutes=5),
        )
        if result.status is not FVGRejectionStatus.WAITING:
            return result
        event_at += timedelta(minutes=5)
    return result


def orchestrate_one_symbol_crowding_snapshot(
    snapshot: DerivativesSnapshot,
    *,
    symbol: str,
) -> OneSymbolCrowdingOrchestration:
    """Compose a cutoff snapshot into causal lifecycle observations.

    Facts beyond ``snapshot.cutoff_at`` are ignored defensively.  The function
    is deterministic, performs no I/O, and preserves right-censored ACTIVE
    episodes instead of making them disappear from reconciliation.
    """
    cutoff_at = _utc(snapshot.cutoff_at, "snapshot.cutoff_at")
    if not symbol or symbol != symbol.upper():
        raise ValueError("symbol must be non-empty uppercase")
    if symbol not in snapshot.cohort:
        raise ValueError("symbol must belong to the snapshot cohort")

    def visible(items):
        return tuple(
            item
            for item in items
            if item.symbol == symbol
            and item.event_at <= cutoff_at
            and item.available_at <= cutoff_at
            and item.received_at <= cutoff_at
        )

    klines = visible(snapshot.klines)
    open_interest = visible(snapshot.open_interest)
    premiums = visible(snapshot.premiums)
    funding = visible(snapshot.funding)
    instruments = tuple(
        item
        for item in snapshot.instruments
        if item.symbol == symbol
        and item.snapshot_at <= cutoff_at
        and item.available_at <= cutoff_at
        and item.received_at <= cutoff_at
    )
    if len({item.event_at for item in klines}) != len(klines):
        raise ValueError("visible 5m kline event times must be unique")
    if len({item.event_at for item in premiums}) != len(premiums):
        raise ValueError("visible premium event times must be unique")

    ordered_klines = tuple(sorted(klines, key=lambda item: item.event_at))
    bars = tuple(_candle(item) for item in ordered_klines)
    aggregator = TimeframeAggregator()
    base_segments = _contiguous_segments(bars, interval=timedelta(minutes=5))
    one_hour_bars = tuple(
        item
        for segment in base_segments
        for item in aggregator.aggregate_candles(list(segment), "1h")
    )
    four_hour_bars = tuple(
        item
        for segment in base_segments
        for item in aggregator.aggregate_candles(list(segment), "4h")
    )
    internal_swings = _detect_swings(bars, interval=timedelta(minutes=5))
    one_hour_swings = _detect_swings(one_hour_bars, interval=timedelta(hours=1))
    four_hour_swings = _detect_swings(four_hour_bars, interval=timedelta(hours=4))
    external_swings = (*one_hour_swings, *four_hour_swings)

    funding_states = tuple(
        observe_funding_tail(
            funding,
            premium,
            decision_at=premium.available_at,
        )
        for premium in sorted(premiums, key=lambda item: (item.event_at, item.available_at))
    )
    funding_resets = observe_settled_funding_resets(
        funding,
        symbol=symbol,
        decision_at=cutoff_at,
    )
    initial_machine = observe_funding_episode_transitions(
        funding_states,
        symbol=symbol,
        decision_at=cutoff_at,
        resets=funding_resets,
    )
    premium_by_event: dict[datetime, PremiumSnapshot] = {
        item.event_at: item for item in premiums
    }
    lifecycles: list[CrowdingEpisodeLifecycleObservation] = []

    for episode in initial_machine.episode_starts:
        reset_termination = next(
            (
                item
                for item in initial_machine.terminations
                if item.episode_key == episode.episode_key
                and item.reason
                is FundingEpisodeTerminationReason.CENTRAL_SETTLEMENT_RESET
            ),
            None,
        )
        funding_reset = (
            next(
                item
                for item in funding_resets
                if reset_termination is not None
                and item.available_at == reset_termination.terminal_at
                and item.settlement_at >= episode.episode_started_at
            )
            if reset_termination is not None
            else None
        )
        component_cutoff = min(
            cutoff_at,
            episode.episode_expires_at,
            funding_reset.available_at if funding_reset is not None else cutoff_at,
        )
        oi = observe_oi_buildup(
            open_interest,
            symbol=symbol,
            event_at=episode.episode_started_at,
            decision_at=component_cutoff,
        )
        components: dict[str, object] = {}
        if oi.status is OIBuildupStatus.READY and oi.qualifies is True:
            premium = premium_by_event[episode.episode_started_at]
            target = select_nearest_confirmed_four_hour_swing(
                four_hour_swings,
                symbol=symbol,
                squeeze_direction=episode.squeeze_direction,
                reference_price=float(premium.mark_price),
                as_of=episode.episode_started_at,
            )
            available_episode_bars = tuple(
                item
                for item in bars
                if episode.episode_started_at <= item.event_time
                and item.available_at <= component_cutoff
            )
            if target is not None and available_episode_bars:
                raid = _first_raid_terminal(
                    bars,
                    target=target,
                    episode_started_at=episode.episode_started_at,
                    latest_event_at=available_episode_bars[-1].event_time,
                )
                if raid is not None:
                    components["raid"] = raid
                if raid is not None and raid.status is FirstSwingRaidStatus.RAID_RECLAIMED:
                    mss = _first_mss_terminal(
                        bars,
                        internal_swings,
                        raid=raid.first_trade_through_bar,
                        squeeze_direction=episode.squeeze_direction,
                        cutoff_at=component_cutoff,
                    )
                    if mss is not None:
                        components["mss"] = mss
                    if mss is not None and mss.status is PostRaidMSSStatus.CONFIRMED:
                        window_events = tuple(
                            item.event_time
                            for item in bars
                            if raid.first_trade_through_bar.event_time
                            <= item.event_time
                            <= mss.confirmation_bar.event_time
                        )
                        participation: tuple[QuoteVolumeParticipationObservation, ...] = tuple(
                            observe_quote_volume_participation(
                                ordered_klines,
                                symbol=symbol,
                                event_at=event_at,
                                decision_at=event_at + timedelta(minutes=5),
                            )
                            for event_at in window_events
                        )
                        components["participation"] = participation
                        if all(
                            item.status is QuoteVolumeParticipationStatus.READY
                            for item in participation
                        ) and any(
                            item.qualifies is True for item in participation
                        ):
                            fvg = observe_earliest_raid_to_mss_fvg(
                                bars,
                                mss=mss,
                                decision_at=mss.confirmation_bar.available_at,
                            )
                            components["fvg"] = fvg
                            if fvg.status is RaidToMSSFVGStatus.OWNED:
                                rejection = _first_retrace_terminal(
                                    bars,
                                    ownership=fvg,
                                    cutoff_at=component_cutoff,
                                )
                                if rejection is not None:
                                    components["rejection"] = rejection
                                if (
                                    rejection is not None
                                    and rejection.status
                                    is FVGRejectionStatus.REJECTION_CONFIRMED
                                ):
                                    entry = observe_next_contiguous_five_minute_open(
                                        bars,
                                        rejection=rejection,
                                        decision_at=component_cutoff,
                                    )
                                    components["entry"] = entry
                                    if entry.status is FiveMinuteEntryReferenceStatus.OWNED:
                                        stop = observe_structural_stop(
                                            entry,
                                            rejection,
                                            instruments,
                                            venue=VENUE,
                                            decision_at=entry.evidence_available_at,
                                        )
                                        components["stop"] = stop
                                        if stop.status is StructuralStopStatus.READY:
                                            causal_target = observe_causal_target(
                                                entry,
                                                stop,
                                                external_swings,
                                                decision_at=entry.evidence_available_at,
                                            )
                                            components["target"] = causal_target
                                            if causal_target.status is CausalTargetStatus.OWNED:
                                                payoff = observe_payoff_geometry_1x(
                                                    entry,
                                                    stop,
                                                    causal_target,
                                                    decision_at=entry.evidence_available_at,
                                                )
                                                components["payoff"] = payoff
                                                if payoff.status is not PayoffGeometryStatus.INVALID_PAYOFF_GEOMETRY:
                                                    components["cost_stress"] = observe_payoff_cost_stress(
                                                        payoff,
                                                        decision_at=payoff.decision_at,
                                                    )

        lifecycles.append(
            assemble_crowding_episode_lifecycle(
                episode_start=episode,
                oi_buildup=oi,
                decision_at=cutoff_at,
                funding_reset=funding_reset,
                **components,
            )
        )

    terminal = tuple(item for item in lifecycles if item.terminal)
    final_machine = observe_funding_episode_transitions(
        funding_states,
        symbol=symbol,
        decision_at=cutoff_at,
        resets=funding_resets,
        terminal_lifecycles=terminal,
    )
    return OneSymbolCrowdingOrchestration(
        symbol=symbol,
        cutoff_at=cutoff_at,
        funding_states=funding_states,
        funding_resets=funding_resets,
        episode_machine=final_machine,
        lifecycles=tuple(lifecycles),
        five_minute_bar_count=len(bars),
        one_hour_swing_count=len(one_hour_swings),
        four_hour_swing_count=len(four_hour_swings),
    )
