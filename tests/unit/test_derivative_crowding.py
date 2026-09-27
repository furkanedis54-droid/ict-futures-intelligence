from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from core.domain import Candlestick, FVGType, MarketTrend, SwingPoint, SwingType
from data.derivative_observations import (
    FundingSettlement,
    InstrumentSnapshot,
    OpenInterest5m,
    PerpetualKline5m,
    PremiumSnapshot,
)
from features.derivative_crowding import (
    CausalTargetStatus,
    CostStressStatus,
    CrowdingEpisodeLifecycleStatus,
    FundingEpisodeMachineStatus,
    FundingEpisodeTerminationReason,
    FirstSwingRaidStatus,
    FirstSwingRaidObservation,
    FiveMinuteEntryReferenceStatus,
    FVGRejectionStatus,
    FundingTailState,
    FundingTailStatus,
    FundingTailObservation,
    FundingEpisodeResetObservation,
    OIBuildupObservation,
    OIBuildupStatus,
    PayoffGeometryStatus,
    PostRaidMSSStatus,
    QuoteVolumeParticipationStatus,
    QuoteVolumeParticipationObservation,
    RaidToMSSFVGObservation,
    RaidToMSSFVGStatus,
    StructuralStopStatus,
    assemble_crowding_episode_lifecycle,
    deduplicate_crowding_episode_lifecycles,
    empirical_nearest_rank,
    observe_funding_tail,
    observe_settled_funding_resets,
    observe_funding_episode_transitions,
    observe_first_five_minute_swing_raid,
    observe_first_fvg_retrace_rejection,
    observe_next_contiguous_five_minute_open,
    observe_earliest_raid_to_mss_fvg,
    observe_causal_target,
    observe_oi_buildup,
    observe_payoff_geometry_1x,
    observe_payoff_cost_stress,
    observe_post_raid_mss,
    observe_quote_volume_participation,
    observe_structural_stop,
    required_oi_observation_count,
    select_nearest_confirmed_four_hour_swing,
)
from engine.structure import SwingDetector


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


def test_settled_central_reset_uses_excluding_past_only_distribution() -> None:
    rates = (Decimal("-0.0001"), Decimal("0"), Decimal("0.0001"))
    history = [
        settlement(index, interval_hours=8, hourly_rate=rates[index % 3])
        for index in range(92)
    ]

    resets = observe_settled_funding_resets(
        history,
        symbol="BTCUSDT",
        decision_at=history[-1].available_at,
    )

    assert len(resets) == 1
    assert resets[0].settlement_at == history[-1].event_at
    assert resets[0].available_at == history[-1].available_at
    assert resets[0].state is FundingTailState.CENTRAL

    tail = replace(
        history[-1],
        funding_rate=Decimal("0.001") * Decimal(8),
    )
    assert observe_settled_funding_resets(
        [*history[:-1], tail],
        symbol="BTCUSDT",
        decision_at=tail.available_at,
    ) == ()


def test_future_settlement_cannot_publish_a_reset_early() -> None:
    rates = (Decimal("-0.0001"), Decimal("0"), Decimal("0.0001"))
    history = [
        settlement(index, interval_hours=8, hourly_rate=rates[index % 3])
        for index in range(92)
    ]

    assert observe_settled_funding_resets(
        history,
        symbol="BTCUSDT",
        decision_at=history[-1].event_at,
    ) == ()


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
    assert ready.event_at == current.event_at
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


def oi_history(*, comparison_days: int = 1) -> list[OpenInterest5m]:
    count = required_oi_observation_count(
        comparison_days=comparison_days, lag_intervals=12
    )
    first = START
    return [
        OpenInterest5m(
            symbol="BTCUSDT",
            event_at=first + timedelta(minutes=5 * index),
            received_at=first + timedelta(minutes=5 * index, seconds=1),
            available_at=first + timedelta(minutes=5 * index, seconds=1),
            raw_sha256=HASH,
            contracts=Decimal(2) ** index,
            quote_value=Decimal(10) ** (index + 1),
        )
        for index in range(count)
    ]


def test_oi_warmup_requires_8653_observations_for_30_day_distribution() -> None:
    assert required_oi_observation_count() == 8653


def test_oi_buildup_uses_exact_past_window_and_inclusive_percentile_tie() -> None:
    history = oi_history()
    current = history[-1]

    result = observe_oi_buildup(
        history,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        comparison_days=1,
    )

    assert result.status is OIBuildupStatus.READY
    assert result.required_observation_count == 301
    assert result.comparison_change_count == 288
    assert result.missing_observation_count == 0
    assert result.log_change_1h == result.threshold_75th
    assert result.positive is True
    assert result.qualifies is True
    assert result.source_units == "CONTRACTS"


def test_oi_buildup_requires_positive_change_even_when_threshold_is_lower() -> None:
    history = oi_history()
    current = history[-1]
    replacement = OpenInterest5m(
        symbol=current.symbol,
        event_at=current.event_at,
        received_at=current.received_at,
        available_at=current.available_at,
        raw_sha256="b" * 64,
        contracts=history[-13].contracts,
        quote_value=current.quote_value,
    )

    result = observe_oi_buildup(
        history[:-1] + [replacement],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        comparison_days=1,
    )

    assert result.status is OIBuildupStatus.READY
    assert result.log_change_1h == Decimal(0)
    assert result.positive is False
    assert result.qualifies is False


def test_oi_missing_or_late_history_fails_continuity_closed() -> None:
    history = oi_history()
    current = history[-1]
    missing = observe_oi_buildup(
        history[:100] + history[101:],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        comparison_days=1,
    )
    late_source = history[100]
    late = OpenInterest5m(
        symbol=late_source.symbol,
        event_at=late_source.event_at,
        received_at=current.available_at + timedelta(minutes=1),
        available_at=current.available_at + timedelta(minutes=1),
        raw_sha256="c" * 64,
        contracts=late_source.contracts,
        quote_value=late_source.quote_value,
    )
    unavailable = observe_oi_buildup(
        history[:100] + [late] + history[101:],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        comparison_days=1,
    )

    assert missing.status is OIBuildupStatus.HISTORY_CONTINUITY_UNAVAILABLE
    assert missing.missing_observation_count == 1
    assert unavailable.status is OIBuildupStatus.HISTORY_CONTINUITY_UNAVAILABLE
    assert unavailable.missing_observation_count == 1


def test_oi_current_unavailable_and_non_positive_contracts_have_reason_codes() -> None:
    history = oi_history()
    current = history[-1]
    unavailable = observe_oi_buildup(
        history,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.event_at,
        comparison_days=1,
    )
    zero = OpenInterest5m(
        symbol=current.symbol,
        event_at=current.event_at,
        received_at=current.received_at,
        available_at=current.available_at,
        raw_sha256="e" * 64,
        contracts=Decimal(0),
        quote_value=current.quote_value,
    )
    non_positive = observe_oi_buildup(
        history[:-1] + [zero],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        comparison_days=1,
    )

    assert unavailable.status is OIBuildupStatus.CURRENT_OBSERVATION_NOT_AVAILABLE
    assert non_positive.status is OIBuildupStatus.NON_POSITIVE_CONTRACT_OI


def test_oi_future_suffix_and_quote_value_cannot_change_contract_signal() -> None:
    history = oi_history()
    current = history[-1]
    first = observe_oi_buildup(
        history,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        comparison_days=1,
    )
    future_event = current.event_at + timedelta(minutes=5)
    future = OpenInterest5m(
        symbol="BTCUSDT",
        event_at=future_event,
        received_at=future_event + timedelta(seconds=1),
        available_at=future_event + timedelta(seconds=1),
        raw_sha256="d" * 64,
        contracts=Decimal("1E+999"),
        quote_value=Decimal("1E+999"),
    )
    quote_changed = [
        OpenInterest5m(
            symbol=item.symbol,
            event_at=item.event_at,
            received_at=item.received_at,
            available_at=item.available_at,
            raw_sha256=item.raw_sha256,
            contracts=item.contracts,
            quote_value=Decimal("1"),
        )
        for item in history
    ]

    assert observe_oi_buildup(
        history + [future],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        comparison_days=1,
    ) == first
    assert observe_oi_buildup(
        quote_changed,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        comparison_days=1,
    ) == first


def volume_bar(index: int, quote_volume: Decimal) -> PerpetualKline5m:
    event_at = START + timedelta(minutes=5 * index)
    return PerpetualKline5m(
        symbol="BTCUSDT",
        event_at=event_at,
        received_at=event_at + timedelta(minutes=5, seconds=1),
        available_at=event_at + timedelta(minutes=5, milliseconds=1),
        raw_sha256=HASH,
        open=Decimal("100"),
        high=Decimal("102"),
        low=Decimal("99"),
        close=Decimal("101"),
        base_volume=quote_volume / Decimal("100"),
        quote_volume=quote_volume,
        trade_count=10,
        taker_buy_base=Decimal("0"),
        taker_buy_quote=Decimal("0"),
    )


def volume_history(current_volume: Decimal = Decimal(9)) -> list[PerpetualKline5m]:
    return [volume_bar(index, Decimal(index + 1)) for index in range(10)] + [
        volume_bar(10, current_volume)
    ]


def test_quote_volume_uses_2016_prior_bars_by_default() -> None:
    current = volume_bar(2016, Decimal("1"))
    result = observe_quote_volume_participation(
        [current],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
    )

    assert result.baseline_bar_count == 2016
    assert result.required_bar_count == 2017
    assert result.status is QuoteVolumeParticipationStatus.HISTORY_CONTINUITY_UNAVAILABLE
    assert result.missing_bar_count == 2016


def test_quote_volume_excludes_current_bar_and_includes_percentile_tie() -> None:
    history = volume_history()
    current = history[-1]

    result = observe_quote_volume_participation(
        history,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        baseline_bar_count=10,
    )

    assert result.status is QuoteVolumeParticipationStatus.READY
    assert result.threshold_90th == Decimal(9)
    assert result.quote_volume == Decimal(9)
    assert result.qualifies is True
    assert result.source_units == "PERPETUAL_QUOTE_NOTIONAL"


def test_quote_volume_candidate_cannot_raise_its_own_threshold() -> None:
    history = volume_history(current_volume=Decimal(1000))
    current = history[-1]

    result = observe_quote_volume_participation(
        history,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        baseline_bar_count=10,
    )

    assert result.threshold_90th == Decimal(9)
    assert result.quote_volume == Decimal(1000)
    assert result.qualifies is True


def test_quote_volume_missing_or_late_bar_fails_continuity_closed() -> None:
    history = volume_history()
    current = history[-1]
    missing = observe_quote_volume_participation(
        history[:3] + history[4:],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        baseline_bar_count=10,
    )
    source = history[3]
    late = PerpetualKline5m(
        symbol=source.symbol,
        event_at=source.event_at,
        received_at=current.available_at + timedelta(minutes=1),
        available_at=current.available_at + timedelta(minutes=1),
        raw_sha256="f" * 64,
        open=source.open,
        high=source.high,
        low=source.low,
        close=source.close,
        base_volume=source.base_volume,
        quote_volume=source.quote_volume,
        trade_count=source.trade_count,
        taker_buy_base=source.taker_buy_base,
        taker_buy_quote=source.taker_buy_quote,
    )
    unavailable = observe_quote_volume_participation(
        history[:3] + [late] + history[4:],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        baseline_bar_count=10,
    )

    assert missing.status is QuoteVolumeParticipationStatus.HISTORY_CONTINUITY_UNAVAILABLE
    assert missing.missing_bar_count == 1
    assert unavailable.status is QuoteVolumeParticipationStatus.HISTORY_CONTINUITY_UNAVAILABLE
    assert unavailable.missing_bar_count == 1


def test_quote_volume_current_must_be_closed_and_available() -> None:
    history = volume_history()
    current = history[-1]

    result = observe_quote_volume_participation(
        history,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.event_at + timedelta(minutes=4),
        baseline_bar_count=10,
    )

    assert result.status is QuoteVolumeParticipationStatus.CURRENT_BAR_NOT_AVAILABLE


def test_quote_volume_future_suffix_and_other_fields_cannot_rewrite_result() -> None:
    history = volume_history()
    current = history[-1]
    first = observe_quote_volume_participation(
        history,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        baseline_bar_count=10,
    )
    future = volume_bar(11, Decimal("1E+99"))
    altered = [
        PerpetualKline5m(
            symbol=item.symbol,
            event_at=item.event_at,
            received_at=item.received_at,
            available_at=item.available_at,
            raw_sha256=item.raw_sha256,
            open=Decimal("200"),
            high=Decimal("202"),
            low=Decimal("199"),
            close=Decimal("201"),
            base_volume=Decimal("999"),
            quote_volume=item.quote_volume,
            trade_count=999,
            taker_buy_base=Decimal("999"),
            taker_buy_quote=Decimal("999"),
        )
        for item in history
    ]

    assert observe_quote_volume_participation(
        history + [future],
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        baseline_bar_count=10,
    ) == first
    assert observe_quote_volume_participation(
        altered,
        symbol="BTCUSDT",
        event_at=current.event_at,
        decision_at=current.available_at,
        baseline_bar_count=10,
    ) == first


def structure_bar(
    index: int,
    *,
    timeframe: str,
    minutes: int,
    high: float,
    low: float,
    close: float,
) -> Candlestick:
    event_at = START + timedelta(minutes=minutes * index)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe=timeframe,
        event_time=event_at,
        available_at=event_at + timedelta(minutes=minutes),
        open=close,
        high=high,
        low=low,
        close=close,
        volume=100.0,
    )


def confirmed_high_target() -> SwingPoint:
    bars = [
        structure_bar(index, timeframe="4h", minutes=240, high=high, low=90, close=95)
        for index, high in enumerate((100, 102, 110, 105, 103))
    ]
    return SwingDetector().detect_swings(bars)[0]


def raid_bar(index: int, *, high: float, low: float, close: float) -> Candlestick:
    target = confirmed_high_target()
    episode = target.confirmed_at
    event_at = episode + timedelta(minutes=5 * index)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="5m",
        event_time=event_at,
        available_at=event_at + timedelta(minutes=5),
        open=close,
        high=high,
        low=low,
        close=close,
        volume=100.0,
    )


def test_four_hour_swing_is_unavailable_until_second_right_bar_closes() -> None:
    bars = [
        structure_bar(index, timeframe="4h", minutes=240, high=high, low=90, close=95)
        for index, high in enumerate((100, 102, 110, 105, 103))
    ]
    assert SwingDetector().detect_swings(bars[:-1]) == []
    target = SwingDetector().detect_swings(bars)[0]

    assert select_nearest_confirmed_four_hour_swing(
        [target],
        symbol="BTCUSDT",
        squeeze_direction=MarketTrend.BULLISH,
        reference_price=100,
        as_of=target.confirmed_at - timedelta(microseconds=1),
    ) is None
    assert select_nearest_confirmed_four_hour_swing(
        [target],
        symbol="BTCUSDT",
        squeeze_direction=MarketTrend.BULLISH,
        reference_price=100,
        as_of=target.confirmed_at,
    ) == target


def test_nearest_swing_selection_is_directional_and_future_suffix_invariant() -> None:
    target = confirmed_high_target()
    farther = SwingPoint(
        symbol="BTCUSDT",
        timeframe="4h",
        swing_type=SwingType.SWING_HIGH,
        price=120,
        event_time=target.event_time - timedelta(hours=8),
        confirmed_at=target.confirmed_at - timedelta(hours=8),
        bar_index=0,
    )
    future_closer = SwingPoint(
        symbol="BTCUSDT",
        timeframe="4h",
        swing_type=SwingType.SWING_HIGH,
        price=105,
        event_time=target.event_time + timedelta(hours=4),
        confirmed_at=target.confirmed_at + timedelta(hours=12),
        bar_index=3,
    )

    assert select_nearest_confirmed_four_hour_swing(
        [farther, target, future_closer],
        symbol="BTCUSDT",
        squeeze_direction=MarketTrend.BULLISH,
        reference_price=100,
        as_of=target.confirmed_at,
    ) == target
    assert select_nearest_confirmed_four_hour_swing(
        [farther, target],
        symbol="BTCUSDT",
        squeeze_direction=MarketTrend.BEARISH,
        reference_price=100,
        as_of=target.confirmed_at,
    ) is None


def test_first_trade_through_reclaim_owns_the_raid() -> None:
    target = confirmed_high_target()
    bars = [
        raid_bar(0, high=109, low=107, close=108),
        raid_bar(1, high=111, low=108, close=110),
        raid_bar(2, high=112, low=108, close=109),
    ]

    result = observe_first_five_minute_swing_raid(
        bars,
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )

    assert result.status is FirstSwingRaidStatus.RAID_RECLAIMED
    assert result.first_trade_through_bar == bars[1]
    assert result.expected_bar_count == 3
    assert result.missing_bar_count == 0


def test_first_trade_through_without_reclaim_is_terminal() -> None:
    target = confirmed_high_target()
    bars = [
        raid_bar(0, high=111, low=108, close=110.5),
        raid_bar(1, high=112, low=108, close=109),
    ]

    result = observe_first_five_minute_swing_raid(
        bars,
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )

    assert result.status is FirstSwingRaidStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED
    assert result.first_trade_through_bar == bars[0]
    assert result.strict_first_trade_through_terminal is True


def test_no_trade_through_is_an_explicit_non_event() -> None:
    target = confirmed_high_target()
    bars = [
        raid_bar(0, high=109, low=107, close=108),
        raid_bar(1, high=110, low=108, close=109),
    ]

    result = observe_first_five_minute_swing_raid(
        bars,
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )

    assert result.status is FirstSwingRaidStatus.NO_TRADE_THROUGH
    assert result.first_trade_through_bar is None


def test_low_raid_is_symmetric() -> None:
    high = confirmed_high_target()
    target = SwingPoint(
        symbol="BTCUSDT",
        timeframe="4h",
        swing_type=SwingType.SWING_LOW,
        price=90,
        event_time=high.event_time,
        confirmed_at=high.confirmed_at,
        bar_index=high.bar_index,
    )
    bars = [raid_bar(0, high=93, low=91, close=92), raid_bar(1, high=92, low=89, close=90)]

    result = observe_first_five_minute_swing_raid(
        bars,
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )

    assert result.status is FirstSwingRaidStatus.RAID_RECLAIMED
    assert result.first_trade_through_bar == bars[1]


def test_raid_missing_bar_fails_closed_and_future_suffix_cannot_rewrite() -> None:
    target = confirmed_high_target()
    bars = [
        raid_bar(0, high=109, low=107, close=108),
        raid_bar(1, high=111, low=108, close=110),
        raid_bar(2, high=109, low=107, close=108),
    ]
    first = observe_first_five_minute_swing_raid(
        bars,
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )
    missing = observe_first_five_minute_swing_raid(
        [bars[0], bars[2]],
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )
    late_middle = Candlestick(
        symbol=bars[1].symbol,
        timeframe=bars[1].timeframe,
        event_time=bars[1].event_time,
        available_at=bars[-1].available_at + timedelta(minutes=1),
        open=bars[1].open,
        high=bars[1].high,
        low=bars[1].low,
        close=bars[1].close,
        volume=bars[1].volume,
    )
    late = observe_first_five_minute_swing_raid(
        [bars[0], late_middle, bars[2]],
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )
    future = raid_bar(3, high=1000, low=1, close=999)

    assert missing.status is FirstSwingRaidStatus.DATA_CONTINUITY_UNAVAILABLE
    assert missing.missing_bar_count == 1
    assert late.status is FirstSwingRaidStatus.DATA_CONTINUITY_UNAVAILABLE
    assert late.missing_bar_count == 1
    assert observe_first_five_minute_swing_raid(
        bars + [future],
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    ) == first


def internal_swing(
    swing_type: SwingType,
    price: float,
    *,
    event_at: datetime,
    confirmed_at: datetime,
    bar_index: int,
) -> SwingPoint:
    return SwingPoint(
        symbol="BTCUSDT",
        timeframe="5m",
        swing_type=swing_type,
        price=price,
        event_time=event_at,
        confirmed_at=confirmed_at,
        bar_index=bar_index,
    )


def test_post_raid_mss_uses_latest_swing_known_at_each_bar_open() -> None:
    raid = raid_bar(0, high=111, low=108, close=109)
    older = internal_swing(
        SwingType.SWING_LOW,
        105,
        event_at=raid.event_time - timedelta(minutes=20),
        confirmed_at=raid.event_time - timedelta(minutes=10),
        bar_index=1,
    )
    latest = internal_swing(
        SwingType.SWING_LOW,
        100,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=2,
    )
    bars = [
        raid_bar(1, high=108, low=101, close=102),
        raid_bar(2, high=103, low=98, close=99),
    ]

    result = observe_post_raid_mss(
        bars,
        [older, latest],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )

    assert result.status is PostRaidMSSStatus.CONFIRMED
    assert result.reversal_direction is MarketTrend.BEARISH
    assert result.broken_internal_swing == latest
    assert result.confirmation_bar == bars[1]
    assert result.observed_bar_count == 2


def test_mss_anchor_confirmed_at_bar_close_cannot_be_used_at_bar_open() -> None:
    raid = raid_bar(0, high=111, low=108, close=109)
    first = raid_bar(1, high=108, low=98, close=99)
    second = raid_bar(2, high=104, low=100, close=103)
    late_anchor = internal_swing(
        SwingType.SWING_LOW,
        100,
        event_at=raid.event_time - timedelta(minutes=5),
        confirmed_at=first.available_at,
        bar_index=3,
    )

    result = observe_post_raid_mss(
        [first, second],
        [late_anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=second.event_time,
        decision_at=second.available_at,
    )

    assert result.status is PostRaidMSSStatus.WAITING
    assert result.confirmation_bar is None


def test_mss_requires_strict_close_not_wick_or_equal_close() -> None:
    raid = raid_bar(0, high=111, low=108, close=109)
    anchor = internal_swing(
        SwingType.SWING_LOW,
        100,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    wick_only = raid_bar(1, high=103, low=98, close=101)
    equal = raid_bar(2, high=102, low=99, close=100)

    result = observe_post_raid_mss(
        [wick_only, equal],
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=equal.event_time,
        decision_at=equal.available_at,
    )

    assert result.status is PostRaidMSSStatus.WAITING


def test_post_raid_mss_is_long_short_symmetric() -> None:
    raid = raid_bar(0, high=92, low=89, close=90)
    anchor = internal_swing(
        SwingType.SWING_HIGH,
        100,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    break_bar = raid_bar(1, high=102, low=99, close=101)

    result = observe_post_raid_mss(
        [break_bar],
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BEARISH,
        observed_through_event_at=break_bar.event_time,
        decision_at=break_bar.available_at,
    )

    assert result.status is PostRaidMSSStatus.CONFIRMED
    assert result.reversal_direction is MarketTrend.BULLISH
    assert result.broken_internal_swing == anchor


def test_mss_expires_after_exactly_six_closed_bars() -> None:
    raid = raid_bar(0, high=111, low=108, close=109)
    anchor = internal_swing(
        SwingType.SWING_LOW,
        100,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    bars = [raid_bar(index, high=105, low=100, close=101) for index in range(1, 7)]

    before = observe_post_raid_mss(
        bars[:5],
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=bars[4].event_time,
        decision_at=bars[4].available_at,
    )
    expired = observe_post_raid_mss(
        bars,
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )

    assert before.status is PostRaidMSSStatus.WAITING
    assert expired.status is PostRaidMSSStatus.EXPIRED
    assert expired.observed_bar_count == 6


def test_mss_without_matching_anchor_is_terminal_at_deadline() -> None:
    raid = raid_bar(0, high=111, low=108, close=109)
    wrong_side_anchor = internal_swing(
        SwingType.SWING_HIGH,
        110,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    bars = [raid_bar(index, high=105, low=100, close=101) for index in range(1, 7)]

    result = observe_post_raid_mss(
        bars,
        [wrong_side_anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )

    assert result.status is PostRaidMSSStatus.INTERNAL_SWING_UNAVAILABLE
    assert result.observed_bar_count == 6


def test_mss_missing_or_late_bar_fails_closed() -> None:
    raid = raid_bar(0, high=111, low=108, close=109)
    anchor = internal_swing(
        SwingType.SWING_LOW,
        100,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    bars = [raid_bar(index, high=105, low=101, close=102) for index in range(1, 4)]
    missing = observe_post_raid_mss(
        [bars[0], bars[2]],
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )
    late_middle = Candlestick(
        symbol=bars[1].symbol,
        timeframe=bars[1].timeframe,
        event_time=bars[1].event_time,
        available_at=bars[-1].available_at + timedelta(minutes=1),
        open=bars[1].open,
        high=bars[1].high,
        low=bars[1].low,
        close=bars[1].close,
        volume=bars[1].volume,
    )
    late = observe_post_raid_mss(
        [bars[0], late_middle, bars[2]],
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=bars[-1].event_time,
        decision_at=bars[-1].available_at,
    )

    assert missing.status is PostRaidMSSStatus.DATA_CONTINUITY_UNAVAILABLE
    assert missing.missing_bar_count == 1
    assert late.status is PostRaidMSSStatus.DATA_CONTINUITY_UNAVAILABLE
    assert late.missing_bar_count == 1


def test_mss_future_suffix_cannot_rewrite_confirmation() -> None:
    raid = raid_bar(0, high=111, low=108, close=109)
    anchor = internal_swing(
        SwingType.SWING_LOW,
        100,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    first = raid_bar(1, high=102, low=98, close=99)
    future_bar = raid_bar(2, high=1000, low=1, close=999)
    future_swing = internal_swing(
        SwingType.SWING_LOW,
        50,
        event_at=future_bar.event_time,
        confirmed_at=future_bar.available_at + timedelta(minutes=10),
        bar_index=99,
    )
    initial = observe_post_raid_mss(
        [first],
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=first.event_time,
        decision_at=first.available_at,
    )

    assert observe_post_raid_mss(
        [first, future_bar],
        [anchor, future_swing],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=first.event_time,
        decision_at=first.available_at,
    ) == initial


def confirmed_bearish_mss_window() -> tuple[
    PostRaidMSSObservation, list[Candlestick]
]:
    raid = raid_bar(0, high=111, low=108, close=109)
    anchor = internal_swing(
        SwingType.SWING_LOW,
        96,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    post = [
        raid_bar(1, high=107, low=102, close=104),
        raid_bar(2, high=100, low=96, close=97),
        raid_bar(3, high=98, low=94, close=95),
    ]
    mss = observe_post_raid_mss(
        post,
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=post[-1].event_time,
        decision_at=post[-1].available_at,
    )
    assert mss.status is PostRaidMSSStatus.CONFIRMED
    return mss, [raid, *post]


def test_raid_to_mss_owns_earliest_directional_fvg_at_third_close() -> None:
    mss, bars = confirmed_bearish_mss_window()

    result = observe_earliest_raid_to_mss_fvg(
        bars,
        mss=mss,
        decision_at=mss.confirmation_bar.available_at,
    )

    assert result.status is RaidToMSSFVGStatus.OWNED
    assert result.owned_fvg is not None
    assert result.owned_fvg.fvg_type is FVGType.BEARISH
    assert result.owned_fvg.created_at == bars[2].available_at
    assert result.owned_fvg.top_price == bars[0].low
    assert result.owned_fvg.bottom_price == bars[2].high
    assert result.source_bars == tuple(bars[:3])
    assert result.directional_candidate_count == 2


def test_raid_to_mss_fvg_is_directionally_symmetric() -> None:
    raid = raid_bar(0, high=92, low=89, close=90)
    anchor = internal_swing(
        SwingType.SWING_HIGH,
        100,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    post = [
        raid_bar(1, high=96, low=92, close=94),
        raid_bar(2, high=100, low=97, close=98),
        raid_bar(3, high=103, low=99, close=101),
    ]
    mss = observe_post_raid_mss(
        post,
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BEARISH,
        observed_through_event_at=post[-1].event_time,
        decision_at=post[-1].available_at,
    )

    result = observe_earliest_raid_to_mss_fvg(
        [raid, *post],
        mss=mss,
        decision_at=post[-1].available_at,
    )

    assert result.status is RaidToMSSFVGStatus.OWNED
    assert result.owned_fvg is not None
    assert result.owned_fvg.fvg_type is FVGType.BULLISH
    assert result.owned_fvg.created_at == post[1].available_at


def test_raid_to_mss_reports_no_directional_fvg_without_forcing_one() -> None:
    raid = raid_bar(0, high=105, low=95, close=100)
    anchor = internal_swing(
        SwingType.SWING_LOW,
        98,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    post = [
        raid_bar(1, high=104, low=96, close=100),
        raid_bar(2, high=103, low=95, close=99),
        raid_bar(3, high=102, low=94, close=97),
    ]
    mss = observe_post_raid_mss(
        post,
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BULLISH,
        observed_through_event_at=post[-1].event_time,
        decision_at=post[-1].available_at,
    )

    result = observe_earliest_raid_to_mss_fvg(
        [raid, *post],
        mss=mss,
        decision_at=post[-1].available_at,
    )

    assert result.status is RaidToMSSFVGStatus.NO_ELIGIBLE_FVG
    assert result.owned_fvg is None
    assert result.source_bars is None


def test_raid_to_mss_fvg_missing_or_late_bar_fails_closed() -> None:
    mss, bars = confirmed_bearish_mss_window()
    missing = observe_earliest_raid_to_mss_fvg(
        bars[:1] + bars[2:],
        mss=mss,
        decision_at=mss.confirmation_bar.available_at,
    )
    source = bars[1]
    late = Candlestick(
        symbol=source.symbol,
        timeframe=source.timeframe,
        event_time=source.event_time,
        available_at=mss.confirmation_bar.available_at + timedelta(minutes=1),
        open=source.open,
        high=source.high,
        low=source.low,
        close=source.close,
        volume=source.volume,
    )
    unavailable = observe_earliest_raid_to_mss_fvg(
        [bars[0], late, *bars[2:]],
        mss=mss,
        decision_at=mss.confirmation_bar.available_at,
    )

    assert missing.status is RaidToMSSFVGStatus.DATA_CONTINUITY_UNAVAILABLE
    assert missing.missing_bar_count == 1
    assert unavailable.status is RaidToMSSFVGStatus.DATA_CONTINUITY_UNAVAILABLE
    assert unavailable.missing_bar_count == 1


def test_raid_to_mss_fvg_ignores_future_suffix_and_rejects_duplicates() -> None:
    mss, bars = confirmed_bearish_mss_window()
    first = observe_earliest_raid_to_mss_fvg(
        bars,
        mss=mss,
        decision_at=mss.confirmation_bar.available_at,
    )
    future = raid_bar(4, high=1000, low=1, close=2)

    assert observe_earliest_raid_to_mss_fvg(
        [*bars, future],
        mss=mss,
        decision_at=mss.confirmation_bar.available_at,
    ) == first
    with pytest.raises(ValueError, match="event times must be unique"):
        observe_earliest_raid_to_mss_fvg(
            [*bars, bars[-1]],
            mss=mss,
            decision_at=mss.confirmation_bar.available_at,
        )


def test_raid_to_mss_fvg_rejects_rewritten_window_endpoint() -> None:
    mss, bars = confirmed_bearish_mss_window()
    source = bars[-1]
    rewritten_mss = Candlestick(
        symbol=source.symbol,
        timeframe=source.timeframe,
        event_time=source.event_time,
        available_at=source.available_at,
        open=source.open,
        high=source.high + 1,
        low=source.low,
        close=source.close,
        volume=source.volume,
    )

    with pytest.raises(ValueError, match="endpoints must match"):
        observe_earliest_raid_to_mss_fvg(
            [*bars[:-1], rewritten_mss],
            mss=mss,
            decision_at=mss.confirmation_bar.available_at,
        )


def retrace_bar(
    index: int,
    *,
    open_: float,
    high: float,
    low: float,
    close: float,
) -> Candlestick:
    base = raid_bar(index, high=high, low=low, close=close)
    return Candlestick(
        symbol=base.symbol,
        timeframe=base.timeframe,
        event_time=base.event_time,
        available_at=base.available_at,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=base.volume,
    )


def bearish_fvg_ownership() -> tuple[RaidToMSSFVGObservation, list[Candlestick]]:
    mss, bars = confirmed_bearish_mss_window()
    ownership = observe_earliest_raid_to_mss_fvg(
        bars,
        mss=mss,
        decision_at=mss.confirmation_bar.available_at,
    )
    assert ownership.status is RaidToMSSFVGStatus.OWNED
    return ownership, bars


def bullish_fvg_ownership() -> tuple[RaidToMSSFVGObservation, list[Candlestick]]:
    raid = raid_bar(0, high=92, low=89, close=90)
    anchor = internal_swing(
        SwingType.SWING_HIGH,
        100,
        event_at=raid.event_time - timedelta(minutes=15),
        confirmed_at=raid.event_time,
        bar_index=1,
    )
    post = [
        raid_bar(1, high=96, low=92, close=94),
        raid_bar(2, high=100, low=97, close=98),
        raid_bar(3, high=103, low=99, close=101),
    ]
    mss = observe_post_raid_mss(
        post,
        [anchor],
        raid_bar=raid,
        squeeze_direction=MarketTrend.BEARISH,
        observed_through_event_at=post[-1].event_time,
        decision_at=post[-1].available_at,
    )
    ownership = observe_earliest_raid_to_mss_fvg(
        [raid, *post],
        mss=mss,
        decision_at=post[-1].available_at,
    )
    assert ownership.status is RaidToMSSFVGStatus.OWNED
    return ownership, [raid, *post]


def test_first_partial_retrace_closing_beyond_proximal_edge_confirms() -> None:
    ownership, source = bearish_fvg_ownership()
    touch = retrace_bar(4, open_=99, high=105, low=97, close=99)

    result = observe_first_fvg_retrace_rejection(
        [source[-1], touch],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )

    assert result.status is FVGRejectionStatus.REJECTION_CONFIRMED
    assert result.first_touch_bar == touch
    assert result.terminal_bar == touch
    assert result.observed_bar_count == 2


def test_fvg_retrace_rejection_is_directionally_symmetric() -> None:
    ownership, source = bullish_fvg_ownership()
    touch = retrace_bar(4, open_=101, high=104, low=94, close=101)

    result = observe_first_fvg_retrace_rejection(
        [source[-1], touch],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )

    assert result.status is FVGRejectionStatus.REJECTION_CONFIRMED
    assert result.first_touch_bar == touch


def test_full_mitigation_precedes_apparent_rejection() -> None:
    ownership, source = bearish_fvg_ownership()
    touch = retrace_bar(4, open_=99, high=109, low=97, close=99)

    result = observe_first_fvg_retrace_rejection(
        [source[-1], touch],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )

    assert result.status is FVGRejectionStatus.FVG_FULLY_MITIGATED
    assert result.first_touch_bar == touch


def test_first_touch_without_rejection_is_terminal_and_cannot_be_replaced() -> None:
    ownership, source = bearish_fvg_ownership()
    first_touch = retrace_bar(4, open_=99, high=105, low=98, close=102)
    later_rejection = retrace_bar(5, open_=102, high=104, low=97, close=99)

    result = observe_first_fvg_retrace_rejection(
        [source[-1], first_touch, later_rejection],
        ownership=ownership,
        observed_through_event_at=later_rejection.event_time,
        decision_at=later_rejection.available_at,
    )

    assert result.status is FVGRejectionStatus.FIRST_TOUCH_NO_REJECTION
    assert result.first_touch_bar == first_touch
    assert result.terminal_bar == first_touch


def test_fvg_touch_and_rejection_boundaries_are_strict_where_frozen() -> None:
    ownership, source = bearish_fvg_ownership()
    gap = ownership.owned_fvg
    assert gap is not None
    equal_close = retrace_bar(
        4,
        open_=gap.bottom_price,
        high=gap.bottom_price,
        low=gap.bottom_price - 1,
        close=gap.bottom_price,
    )

    result = observe_first_fvg_retrace_rejection(
        [source[-1], equal_close],
        ownership=ownership,
        observed_through_event_at=equal_close.event_time,
        decision_at=equal_close.available_at,
    )

    assert result.status is FVGRejectionStatus.FIRST_TOUCH_NO_REJECTION


def test_close_beyond_raid_extreme_precedes_full_mitigation() -> None:
    ownership, source = bearish_fvg_ownership()
    invalidation = retrace_bar(4, open_=105, high=114, low=104, close=112)

    result = observe_first_fvg_retrace_rejection(
        [source[-1], invalidation],
        ownership=ownership,
        observed_through_event_at=invalidation.event_time,
        decision_at=invalidation.available_at,
    )

    assert result.status is FVGRejectionStatus.CLOSE_BEYOND_RAID_EXTREME
    assert result.first_touch_bar is None
    assert result.terminal_bar == invalidation


def test_fvg_touch_waits_five_bars_and_expires_on_sixth() -> None:
    ownership, source = bearish_fvg_ownership()
    untouched = [
        source[-1],
        *[
            retrace_bar(index, open_=97, high=99, low=95, close=97)
            for index in range(4, 9)
        ],
    ]
    waiting = observe_first_fvg_retrace_rejection(
        untouched[:5],
        ownership=ownership,
        observed_through_event_at=untouched[4].event_time,
        decision_at=untouched[4].available_at,
    )
    expired = observe_first_fvg_retrace_rejection(
        untouched,
        ownership=ownership,
        observed_through_event_at=untouched[-1].event_time,
        decision_at=untouched[-1].available_at,
    )

    assert waiting.status is FVGRejectionStatus.WAITING
    assert expired.status is FVGRejectionStatus.ENTRY_EXPIRED
    assert expired.observed_bar_count == 6


def test_fvg_retrace_missing_or_late_bar_fails_closed() -> None:
    ownership, source = bearish_fvg_ownership()
    middle = retrace_bar(4, open_=97, high=99, low=95, close=97)
    last = retrace_bar(5, open_=97, high=99, low=95, close=97)
    missing = observe_first_fvg_retrace_rejection(
        [source[-1], last],
        ownership=ownership,
        observed_through_event_at=last.event_time,
        decision_at=last.available_at,
    )
    late_middle = Candlestick(
        symbol=middle.symbol,
        timeframe=middle.timeframe,
        event_time=middle.event_time,
        available_at=last.available_at + timedelta(minutes=1),
        open=middle.open,
        high=middle.high,
        low=middle.low,
        close=middle.close,
        volume=middle.volume,
    )
    late = observe_first_fvg_retrace_rejection(
        [source[-1], late_middle, last],
        ownership=ownership,
        observed_through_event_at=last.event_time,
        decision_at=last.available_at,
    )

    assert missing.status is FVGRejectionStatus.DATA_CONTINUITY_UNAVAILABLE
    assert missing.missing_bar_count == 1
    assert late.status is FVGRejectionStatus.DATA_CONTINUITY_UNAVAILABLE
    assert late.missing_bar_count == 1


def test_fvg_retrace_ignores_future_suffix_and_rejects_rewritten_mss() -> None:
    ownership, source = bearish_fvg_ownership()
    touch = retrace_bar(4, open_=99, high=105, low=97, close=99)
    initial = observe_first_fvg_retrace_rejection(
        [source[-1], touch],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )
    future = retrace_bar(5, open_=200, high=300, low=1, close=250)

    assert observe_first_fvg_retrace_rejection(
        [source[-1], touch, future],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    ) == initial
    rewritten_mss = retrace_bar(3, open_=95, high=99, low=90, close=94)
    with pytest.raises(ValueError, match="preserve the owned MSS"):
        observe_first_fvg_retrace_rejection(
            [rewritten_mss, touch],
            ownership=ownership,
            observed_through_event_at=touch.event_time,
            decision_at=touch.available_at,
        )


def confirmed_bearish_rejection():
    ownership, source = bearish_fvg_ownership()
    touch = retrace_bar(4, open_=99, high=105, low=97, close=99)
    rejection = observe_first_fvg_retrace_rejection(
        [source[-1], touch],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )
    assert rejection.status is FVGRejectionStatus.REJECTION_CONFIRMED
    return rejection


def test_next_contiguous_open_waits_for_closed_bar_evidence_then_owns_open() -> None:
    rejection = confirmed_bearish_rejection()
    entry = retrace_bar(5, open_=98, high=101, low=96, close=100)
    before_close = observe_next_contiguous_five_minute_open(
        [entry],
        rejection=rejection,
        decision_at=entry.available_at - timedelta(microseconds=1),
    )
    owned = observe_next_contiguous_five_minute_open(
        [entry],
        rejection=rejection,
        decision_at=entry.available_at,
    )

    assert before_close.status is FiveMinuteEntryReferenceStatus.WAITING_FOR_EXACT_BAR_CLOSE
    assert before_close.reference_open_price is None
    assert owned.status is FiveMinuteEntryReferenceStatus.OWNED
    assert owned.reference_entry_at == entry.event_time
    assert owned.evidence_available_at == entry.available_at
    assert owned.reference_open_price == entry.open
    assert owned.observation_only is True


def test_next_open_missing_exact_bar_has_no_later_substitute() -> None:
    rejection = confirmed_bearish_rejection()
    later = retrace_bar(6, open_=97, high=100, low=95, close=99)

    result = observe_next_contiguous_five_minute_open(
        [later],
        rejection=rejection,
        decision_at=later.available_at,
    )

    assert result.status is FiveMinuteEntryReferenceStatus.ENTRY_DATA_UNAVAILABLE
    assert result.reference_entry_at is None
    assert result.reference_open_price is None


def test_next_open_rejects_late_evidence_instead_of_retiming_entry() -> None:
    rejection = confirmed_bearish_rejection()
    exact = retrace_bar(5, open_=98, high=101, low=96, close=100)
    late = Candlestick(
        symbol=exact.symbol,
        timeframe=exact.timeframe,
        event_time=exact.event_time,
        available_at=exact.available_at + timedelta(seconds=1),
        open=exact.open,
        high=exact.high,
        low=exact.low,
        close=exact.close,
        volume=exact.volume,
    )

    result = observe_next_contiguous_five_minute_open(
        [late],
        rejection=rejection,
        decision_at=late.available_at,
    )

    assert result.status is FiveMinuteEntryReferenceStatus.ENTRY_DATA_UNAVAILABLE


def test_next_open_result_is_blind_to_same_bar_path_and_future_suffix() -> None:
    rejection = confirmed_bearish_rejection()
    entry = retrace_bar(5, open_=98, high=101, low=96, close=100)
    first = observe_next_contiguous_five_minute_open(
        [entry],
        rejection=rejection,
        decision_at=entry.available_at,
    )
    altered_path = Candlestick(
        symbol=entry.symbol,
        timeframe=entry.timeframe,
        event_time=entry.event_time,
        available_at=entry.available_at,
        open=entry.open,
        high=500,
        low=1,
        close=250,
        volume=999,
    )
    future = retrace_bar(6, open_=250, high=300, low=2, close=10)

    assert observe_next_contiguous_five_minute_open(
        [altered_path, future],
        rejection=rejection,
        decision_at=entry.available_at,
    ) == first


def test_next_open_rejects_duplicate_exact_event_and_unconfirmed_rejection() -> None:
    rejection = confirmed_bearish_rejection()
    entry = retrace_bar(5, open_=98, high=101, low=96, close=100)
    with pytest.raises(ValueError, match="must be unique"):
        observe_next_contiguous_five_minute_open(
            [entry, entry],
            rejection=rejection,
            decision_at=entry.available_at,
        )

    ownership, source = bearish_fvg_ownership()
    untouched = observe_first_fvg_retrace_rejection(
        [source[-1]],
        ownership=ownership,
        observed_through_event_at=source[-1].event_time,
        decision_at=source[-1].available_at,
    )
    with pytest.raises(ValueError, match="rejection must be confirmed"):
        observe_next_contiguous_five_minute_open(
            [entry],
            rejection=untouched,
            decision_at=entry.available_at,
        )


def test_next_open_carries_bullish_direction_without_path_dependency() -> None:
    ownership, source = bullish_fvg_ownership()
    touch = retrace_bar(4, open_=101, high=104, low=94, close=101)
    rejection = observe_first_fvg_retrace_rejection(
        [source[-1], touch],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )
    entry = retrace_bar(5, open_=102, high=105, low=100, close=104)

    result = observe_next_contiguous_five_minute_open(
        [entry],
        rejection=rejection,
        decision_at=entry.available_at,
    )

    assert result.status is FiveMinuteEntryReferenceStatus.OWNED
    assert result.direction is MarketTrend.BULLISH
    assert result.reference_open_price == 102


def instrument_snapshot(
    entry_at: datetime,
    *,
    tick_size: Decimal | None,
    available_offset_minutes: int = -1,
    eligible: bool = True,
    status: str = "TRADING",
) -> InstrumentSnapshot:
    available_at = entry_at + timedelta(minutes=available_offset_minutes)
    return InstrumentSnapshot(
        symbol="BTCUSDT",
        snapshot_at=available_at - timedelta(seconds=2),
        received_at=available_at - timedelta(seconds=1),
        available_at=available_at,
        status=status,
        eligible=eligible,
        onboard_at=None,
        delivery_at=None,
        tick_size=tick_size,
        quantity_step=Decimal("0.001"),
        minimum_notional=Decimal("5"),
        raw_sha256=HASH,
    )


def owned_bearish_entry():
    rejection = confirmed_bearish_rejection()
    entry_bar = retrace_bar(5, open_=98, high=101, low=96, close=100)
    entry = observe_next_contiguous_five_minute_open(
        [entry_bar],
        rejection=rejection,
        decision_at=entry_bar.available_at,
    )
    assert entry.status is FiveMinuteEntryReferenceStatus.OWNED
    return rejection, entry


def test_bearish_structural_stop_rounds_up_then_adds_one_tick() -> None:
    rejection, entry = owned_bearish_entry()
    snapshot = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.7"),
    )

    result = observe_structural_stop(
        entry,
        rejection,
        [snapshot],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )

    assert result.status is StructuralStopStatus.READY
    assert result.raid_extreme == Decimal("111")
    assert result.tick_size == Decimal("0.7")
    assert result.stop_price == Decimal("112.0")
    assert result.stop_distance == Decimal("14.0")
    assert result.adverse_tick_count == 1


def test_bullish_structural_stop_rounds_down_then_subtracts_one_tick() -> None:
    ownership, source = bullish_fvg_ownership()
    touch = retrace_bar(4, open_=101, high=104, low=94, close=101)
    rejection = observe_first_fvg_retrace_rejection(
        [source[-1], touch],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )
    entry_bar = retrace_bar(5, open_=102, high=105, low=100, close=104)
    entry = observe_next_contiguous_five_minute_open(
        [entry_bar],
        rejection=rejection,
        decision_at=entry_bar.available_at,
    )
    snapshot = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.7"),
    )

    result = observe_structural_stop(
        entry,
        rejection,
        [snapshot],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )

    assert result.status is StructuralStopStatus.READY
    assert result.raid_extreme == Decimal("89")
    assert result.stop_price == Decimal("88.2")
    assert result.stop_distance == Decimal("13.8")


def test_structural_stop_uses_latest_tick_known_at_entry_and_ignores_future() -> None:
    rejection, entry = owned_bearish_entry()
    old = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.1"),
        available_offset_minutes=-2,
    )
    latest = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.2"),
        available_offset_minutes=-1,
    )
    future = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.001"),
        available_offset_minutes=1,
    )
    first = observe_structural_stop(
        entry,
        rejection,
        [old, latest],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )

    assert first.tick_size == Decimal("0.2")
    assert observe_structural_stop(
        entry,
        rejection,
        [old, latest, future],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    ) == first


def test_structural_stop_reports_missing_or_invalid_tick_metadata() -> None:
    rejection, entry = owned_bearish_entry()
    future = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.1"),
        available_offset_minutes=1,
    )
    unavailable = observe_structural_stop(
        entry,
        rejection,
        [future],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )
    invalid_snapshot = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=None,
    )
    invalid = observe_structural_stop(
        entry,
        rejection,
        [invalid_snapshot],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )

    assert unavailable.status is StructuralStopStatus.TICK_METADATA_UNAVAILABLE
    assert unavailable.stop_price is None
    assert invalid.status is StructuralStopStatus.TICK_METADATA_INVALID
    assert invalid.stop_price is None


def test_structural_stop_rejects_non_positive_entry_distance() -> None:
    rejection, entry = owned_bearish_entry()
    impossible_entry = replace(entry, reference_open_price=200)
    snapshot = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.1"),
    )

    result = observe_structural_stop(
        impossible_entry,
        rejection,
        [snapshot],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )

    assert result.status is StructuralStopStatus.INVALID_STOP_GEOMETRY
    assert result.stop_distance == Decimal("-88.9")


def test_structural_stop_requires_unique_metadata_and_owned_entry() -> None:
    rejection, entry = owned_bearish_entry()
    snapshot = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.1"),
    )
    with pytest.raises(ValueError, match="snapshots must be unique"):
        observe_structural_stop(
            entry,
            rejection,
            [snapshot, snapshot],
            venue="BINANCE_USDM",
            decision_at=entry.evidence_available_at,
        )
    conflicting = replace(snapshot, tick_size=Decimal("0.2"))
    with pytest.raises(ValueError, match="snapshot identities must be unique"):
        observe_structural_stop(
            entry,
            rejection,
            [snapshot, conflicting],
            venue="BINANCE_USDM",
            decision_at=entry.evidence_available_at,
        )

    waiting_entry = replace(
        entry,
        status=FiveMinuteEntryReferenceStatus.WAITING_FOR_EXACT_BAR_CLOSE,
        reference_entry_at=None,
        evidence_available_at=None,
        reference_open_price=None,
    )
    with pytest.raises(ValueError, match="entry reference must be owned"):
        observe_structural_stop(
            waiting_entry,
            rejection,
            [snapshot],
            venue="BINANCE_USDM",
            decision_at=entry.evidence_available_at,
        )


def test_structural_stop_rejects_invalid_snapshot_chronology() -> None:
    rejection, entry = owned_bearish_entry()
    snapshot = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.1"),
    )
    malformed = replace(
        snapshot,
        snapshot_at=snapshot.available_at + timedelta(seconds=1),
    )

    result = observe_structural_stop(
        entry,
        rejection,
        [malformed],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )

    assert result.status is StructuralStopStatus.TICK_METADATA_INVALID


def ready_bearish_plan():
    rejection, entry = owned_bearish_entry()
    snapshot = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.1"),
    )
    stop = observe_structural_stop(
        entry,
        rejection,
        [snapshot],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )
    assert stop.status is StructuralStopStatus.READY
    return entry, stop


def ready_bullish_plan():
    ownership, source = bullish_fvg_ownership()
    touch = retrace_bar(4, open_=101, high=104, low=94, close=101)
    rejection = observe_first_fvg_retrace_rejection(
        [source[-1], touch],
        ownership=ownership,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )
    entry_bar = retrace_bar(5, open_=102, high=105, low=100, close=104)
    entry = observe_next_contiguous_five_minute_open(
        [entry_bar],
        rejection=rejection,
        decision_at=entry_bar.available_at,
    )
    snapshot = instrument_snapshot(
        entry.reference_entry_at,
        tick_size=Decimal("0.1"),
    )
    stop = observe_structural_stop(
        entry,
        rejection,
        [snapshot],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )
    assert stop.status is StructuralStopStatus.READY
    return entry, stop


def external_swing(
    entry_at: datetime,
    *,
    timeframe: str,
    swing_type: SwingType,
    price: float,
    event_minutes_before: int,
    confirmed_minutes_before: int,
    bar_index: int,
) -> SwingPoint:
    return SwingPoint(
        symbol="BTCUSDT",
        timeframe=timeframe,
        swing_type=swing_type,
        price=price,
        event_time=entry_at - timedelta(minutes=event_minutes_before),
        confirmed_at=entry_at - timedelta(minutes=confirmed_minutes_before),
        bar_index=bar_index,
    )


def test_causal_target_prefers_nearest_valid_one_hour_over_closer_four_hour() -> None:
    entry, stop = ready_bullish_plan()
    one_hour_near = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=110,
        event_minutes_before=180,
        confirmed_minutes_before=60,
        bar_index=1,
    )
    one_hour_far = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=120,
        event_minutes_before=300,
        confirmed_minutes_before=120,
        bar_index=2,
    )
    closer_four_hour = external_swing(
        entry.reference_entry_at,
        timeframe="4h",
        swing_type=SwingType.SWING_HIGH,
        price=105,
        event_minutes_before=720,
        confirmed_minutes_before=240,
        bar_index=3,
    )

    result = observe_causal_target(
        entry,
        stop,
        [one_hour_far, closer_four_hour, one_hour_near],
        decision_at=stop.decision_at,
    )

    assert result.status is CausalTargetStatus.OWNED
    assert result.target_swing == one_hour_near
    assert result.target_price == Decimal("110")
    assert result.target_timeframe == "1h"
    assert result.hierarchy_rank == 1


def test_causal_target_falls_back_to_four_hour_when_no_valid_one_hour() -> None:
    entry, stop = ready_bullish_plan()
    wrong_side = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=98,
        event_minutes_before=180,
        confirmed_minutes_before=60,
        bar_index=1,
    )
    late = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=108,
        event_minutes_before=30,
        confirmed_minutes_before=-1,
        bar_index=2,
    )
    fallback = external_swing(
        entry.reference_entry_at,
        timeframe="4h",
        swing_type=SwingType.SWING_HIGH,
        price=115,
        event_minutes_before=720,
        confirmed_minutes_before=240,
        bar_index=3,
    )

    result = observe_causal_target(
        entry,
        stop,
        [wrong_side, late, fallback],
        decision_at=stop.decision_at,
    )

    assert result.status is CausalTargetStatus.OWNED
    assert result.target_swing == fallback
    assert result.hierarchy_rank == 2


def test_causal_target_is_bearish_symmetric_and_nearest() -> None:
    entry, stop = ready_bearish_plan()
    far = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_LOW,
        price=90,
        event_minutes_before=240,
        confirmed_minutes_before=120,
        bar_index=1,
    )
    near = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_LOW,
        price=95,
        event_minutes_before=180,
        confirmed_minutes_before=60,
        bar_index=2,
    )

    result = observe_causal_target(
        entry,
        stop,
        [far, near],
        decision_at=stop.decision_at,
    )

    assert result.status is CausalTargetStatus.OWNED
    assert result.target_swing == near
    assert result.target_price == Decimal("95")


def test_causal_target_reports_no_destination_without_forcing_wrong_side() -> None:
    entry, stop = ready_bearish_plan()
    wrong_type = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=120,
        event_minutes_before=180,
        confirmed_minutes_before=60,
        bar_index=1,
    )
    wrong_side = external_swing(
        entry.reference_entry_at,
        timeframe="4h",
        swing_type=SwingType.SWING_LOW,
        price=98,
        event_minutes_before=720,
        confirmed_minutes_before=240,
        bar_index=2,
    )

    result = observe_causal_target(
        entry,
        stop,
        [wrong_type, wrong_side],
        decision_at=stop.decision_at,
    )

    assert result.status is CausalTargetStatus.NO_CAUSAL_DESTINATION
    assert result.target_swing is None
    assert result.target_price is None


def test_causal_target_tie_uses_latest_confirmation_and_future_cannot_rewrite() -> None:
    entry, stop = ready_bullish_plan()
    older = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=110,
        event_minutes_before=300,
        confirmed_minutes_before=120,
        bar_index=1,
    )
    latest = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=110,
        event_minutes_before=180,
        confirmed_minutes_before=60,
        bar_index=2,
    )
    future_closer = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=105,
        event_minutes_before=-5,
        confirmed_minutes_before=-10,
        bar_index=3,
    )
    first = observe_causal_target(
        entry,
        stop,
        [older, latest],
        decision_at=stop.decision_at,
    )

    assert first.target_swing == latest
    assert observe_causal_target(
        entry,
        stop,
        [older, latest, future_closer],
        decision_at=stop.decision_at,
    ) == first


def test_causal_target_rejects_conflicting_identity_and_unready_stop() -> None:
    entry, stop = ready_bullish_plan()
    swing = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=SwingType.SWING_HIGH,
        price=110,
        event_minutes_before=180,
        confirmed_minutes_before=60,
        bar_index=1,
    )
    conflicting = replace(swing, price=111)
    with pytest.raises(ValueError, match="swing identities must be unique"):
        observe_causal_target(
            entry,
            stop,
            [swing, conflicting],
            decision_at=stop.decision_at,
        )

    invalid_stop = replace(stop, status=StructuralStopStatus.INVALID_STOP_GEOMETRY)
    with pytest.raises(ValueError, match="stop must be ready"):
        observe_causal_target(
            entry,
            invalid_stop,
            [swing],
            decision_at=stop.decision_at,
        )


def owned_target_at(entry, stop, price: float):
    swing = external_swing(
        entry.reference_entry_at,
        timeframe="1h",
        swing_type=(
            SwingType.SWING_HIGH
            if entry.direction is MarketTrend.BULLISH
            else SwingType.SWING_LOW
        ),
        price=price,
        event_minutes_before=180,
        confirmed_minutes_before=60,
        bar_index=1,
    )
    target = observe_causal_target(
        entry,
        stop,
        [swing],
        decision_at=stop.decision_at,
    )
    assert target.status is CausalTargetStatus.OWNED
    return target


def test_bearish_payoff_geometry_applies_each_cost_to_its_execution_leg() -> None:
    entry, stop = ready_bearish_plan()
    target = owned_target_at(entry, stop, 70)

    result = observe_payoff_geometry_1x(
        entry,
        stop,
        target,
        decision_at=target.decision_at,
    )

    assert result.status is PayoffGeometryStatus.ELIGIBLE_REFERENCE_PLAN
    assert result.entry_price == Decimal("98")
    assert result.stop_price == Decimal("111.1")
    assert result.target_price == Decimal("70")
    assert result.raw_risk == Decimal("13.1")
    assert result.raw_reward == Decimal("28")
    assert result.gross_rr == Decimal("28") / Decimal("13.1")
    assert result.adverse_entry_price == Decimal("97.9804")
    assert result.adverse_target_price == Decimal("70.014")
    assert result.adverse_slippage_amount == Decimal("0.0336")
    assert result.commission_amount == Decimal("0.06719776")
    assert result.one_x_cost_amount == Decimal("0.10079776")
    assert result.net_reward_1x == Decimal("27.89920224")
    assert result.net_rr_1x == Decimal("27.89920224") / Decimal("13.1")
    assert result.funding_included is False
    assert result.holding_path_read is False


def test_bullish_payoff_geometry_is_directionally_symmetric() -> None:
    entry, stop = ready_bullish_plan()
    target = owned_target_at(entry, stop, 130)

    result = observe_payoff_geometry_1x(
        entry,
        stop,
        target,
        decision_at=target.decision_at,
    )

    assert result.status is PayoffGeometryStatus.ELIGIBLE_REFERENCE_PLAN
    assert result.raw_risk == Decimal("13.1")
    assert result.raw_reward == Decimal("28")
    assert result.adverse_entry_price == Decimal("102.0204")
    assert result.adverse_target_price == Decimal("129.974")
    assert result.one_x_cost_amount == Decimal("0.13919776")


def test_payoff_geometry_vetoes_insufficient_net_room() -> None:
    entry, stop = ready_bearish_plan()
    target = owned_target_at(entry, stop, 90)

    result = observe_payoff_geometry_1x(
        entry,
        stop,
        target,
        decision_at=target.decision_at,
    )

    assert result.gross_rr is not None and result.gross_rr < Decimal("1.5")
    assert result.net_rr_1x is not None and result.net_rr_1x < Decimal("1.5")
    assert result.status is PayoffGeometryStatus.INSUFFICIENT_NET_ROOM


def test_payoff_geometry_accepts_exact_inclusive_1_5r_boundary() -> None:
    entry, stop = ready_bearish_plan()
    target = owned_target_at(entry, stop, 78)
    boundary_stop = replace(
        stop,
        stop_price=Decimal("111.2629344"),
        stop_distance=Decimal("13.2629344"),
    )

    result = observe_payoff_geometry_1x(
        entry,
        boundary_stop,
        target,
        decision_at=target.decision_at,
    )

    assert result.net_rr_1x == Decimal("1.5000")
    assert result.status is PayoffGeometryStatus.ELIGIBLE_REFERENCE_PLAN


def test_payoff_geometry_fails_closed_on_non_positive_structural_geometry() -> None:
    entry, stop = ready_bullish_plan()
    target = owned_target_at(entry, stop, 130)
    impossible_stop = replace(
        stop,
        stop_price=Decimal("110"),
        stop_distance=Decimal("-8"),
    )

    result = observe_payoff_geometry_1x(
        entry,
        impossible_stop,
        target,
        decision_at=target.decision_at,
    )

    assert result.status is PayoffGeometryStatus.INVALID_PAYOFF_GEOMETRY
    assert result.gross_rr is None
    assert result.net_rr_1x is None


def test_payoff_geometry_rejects_corrupt_or_unowned_target_chain() -> None:
    entry, stop = ready_bearish_plan()
    target = owned_target_at(entry, stop, 70)
    corrupt = replace(target, target_price=Decimal("69"))
    with pytest.raises(ValueError, match="target price must match"):
        observe_payoff_geometry_1x(
            entry,
            stop,
            corrupt,
            decision_at=target.decision_at,
        )

    unavailable = replace(
        target,
        status=CausalTargetStatus.NO_CAUSAL_DESTINATION,
        target_swing=None,
        target_price=None,
        target_timeframe=None,
    )
    with pytest.raises(ValueError, match="target must be owned"):
        observe_payoff_geometry_1x(
            entry,
            stop,
            unavailable,
            decision_at=target.decision_at,
        )


def eligible_bearish_payoff():
    entry, stop = ready_bearish_plan()
    target = owned_target_at(entry, stop, 70)
    payoff = observe_payoff_geometry_1x(
        entry,
        stop,
        target,
        decision_at=target.decision_at,
    )
    assert payoff.status is PayoffGeometryStatus.ELIGIBLE_REFERENCE_PLAN
    return payoff


def test_cost_stress_reconciles_1x_and_erodes_net_r_monotonically() -> None:
    payoff = eligible_bearish_payoff()

    result = observe_payoff_cost_stress(
        payoff,
        decision_at=payoff.decision_at,
    )

    assert result.status is CostStressStatus.READY
    assert result.multipliers == (1, 2, 3)
    assert tuple(point.multiplier for point in result.points) == (1, 2, 3)
    assert result.points[0].net_rr == payoff.net_rr_1x
    assert result.points[0].total_cost_amount == payoff.one_x_cost_amount
    assert result.points[0].net_rr > result.points[1].net_rr > result.points[2].net_rr
    assert (
        result.points[0].total_cost_amount
        < result.points[1].total_cost_amount
        < result.points[2].total_cost_amount
    )
    assert result.one_x_eligibility_status is payoff.status
    assert result.stress_changes_eligibility is False
    assert result.funding_included is False
    assert result.holding_path_read is False


def test_cost_stress_multiplies_both_fee_and_slippage_legs() -> None:
    payoff = eligible_bearish_payoff()
    result = observe_payoff_cost_stress(
        payoff,
        decision_at=payoff.decision_at,
    )
    one, two, three = result.points

    assert one.commission_bps_per_fill == Decimal("4")
    assert two.commission_bps_per_fill == Decimal("8")
    assert three.commission_bps_per_fill == Decimal("12")
    assert one.adverse_slippage_bps_per_fill == Decimal("2")
    assert two.adverse_slippage_bps_per_fill == Decimal("4")
    assert three.adverse_slippage_bps_per_fill == Decimal("6")
    assert two.adverse_entry_price == Decimal("97.9608")
    assert two.adverse_target_price == Decimal("70.028")
    assert three.adverse_entry_price == Decimal("97.9412")
    assert three.adverse_target_price == Decimal("70.042")


def test_cost_stress_reports_survival_without_becoming_an_eligibility_gate() -> None:
    entry, stop = ready_bearish_plan()
    target = owned_target_at(entry, stop, 78)
    boundary_stop = replace(
        stop,
        stop_price=Decimal("111.2629344"),
        stop_distance=Decimal("13.2629344"),
    )
    payoff = observe_payoff_geometry_1x(
        entry,
        boundary_stop,
        target,
        decision_at=target.decision_at,
    )
    result = observe_payoff_cost_stress(
        payoff,
        decision_at=payoff.decision_at,
    )

    assert payoff.status is PayoffGeometryStatus.ELIGIBLE_REFERENCE_PLAN
    assert result.points[0].survives_1_5r is True
    assert result.points[1].survives_1_5r is False
    assert result.points[2].survives_1_5r is False
    assert result.one_x_eligibility_status is PayoffGeometryStatus.ELIGIBLE_REFERENCE_PLAN
    assert result.stress_changes_eligibility is False


def test_cost_stress_can_report_already_vetoed_1x_geometry() -> None:
    entry, stop = ready_bearish_plan()
    target = owned_target_at(entry, stop, 90)
    payoff = observe_payoff_geometry_1x(
        entry,
        stop,
        target,
        decision_at=target.decision_at,
    )

    result = observe_payoff_cost_stress(
        payoff,
        decision_at=payoff.decision_at,
    )

    assert payoff.status is PayoffGeometryStatus.INSUFFICIENT_NET_ROOM
    assert result.one_x_eligibility_status is PayoffGeometryStatus.INSUFFICIENT_NET_ROOM
    assert all(point.survives_1_5r is False for point in result.points)


def test_cost_stress_is_bullish_symmetric() -> None:
    entry, stop = ready_bullish_plan()
    target = owned_target_at(entry, stop, 130)
    payoff = observe_payoff_geometry_1x(
        entry,
        stop,
        target,
        decision_at=target.decision_at,
    )

    result = observe_payoff_cost_stress(
        payoff,
        decision_at=payoff.decision_at,
    )

    assert result.points[1].adverse_entry_price == Decimal("102.0408")
    assert result.points[1].adverse_target_price == Decimal("129.948")
    assert result.points[0].net_rr > result.points[1].net_rr > result.points[2].net_rr


def test_cost_stress_rejects_invalid_or_corrupt_1x_geometry() -> None:
    payoff = eligible_bearish_payoff()
    corrupt = replace(payoff, net_rr_1x=payoff.net_rr_1x + Decimal("0.01"))
    with pytest.raises(ValueError, match="reconcile exactly"):
        observe_payoff_cost_stress(
            corrupt,
            decision_at=corrupt.decision_at,
        )

    invalid = replace(
        payoff,
        status=PayoffGeometryStatus.INVALID_PAYOFF_GEOMETRY,
        gross_rr=None,
        one_x_cost_amount=None,
        net_reward_1x=None,
        net_rr_1x=None,
    )
    with pytest.raises(ValueError, match="valid payoff geometry"):
        observe_payoff_cost_stress(
            invalid,
            decision_at=invalid.decision_at,
        )

    changed_cost = replace(payoff, commission_bps_per_fill=Decimal("3"))
    with pytest.raises(ValueError, match="frozen 1x contract"):
        observe_payoff_cost_stress(
            changed_cost,
            decision_at=changed_cost.decision_at,
        )


def ready_episode_context(event_at: datetime):
    funding = FundingTailObservation(
        symbol="BTCUSDT",
        event_at=event_at,
        decision_at=event_at,
        status=FundingTailStatus.READY,
        required_settlement_count=91,
        normalized_baseline_count=90,
        state=FundingTailState.UPPER_TAIL,
        indicative_rate_per_hour=Decimal("0.001"),
        lower_tail_threshold=Decimal("-0.0001"),
        upper_tail_threshold=Decimal("0.0001"),
        latest_settlement_at=event_at - timedelta(hours=1),
        current_interval_hours=Decimal("8"),
    )
    oi = OIBuildupObservation(
        symbol="BTCUSDT",
        event_at=event_at,
        decision_at=event_at,
        status=OIBuildupStatus.READY,
        required_observation_count=8653,
        comparison_change_count=8640,
        log_change_1h=Decimal("0.02"),
        threshold_75th=Decimal("0.01"),
        positive=True,
        qualifies=True,
    )
    return funding, oi


def canonical_episode_start(funding: FundingTailObservation):
    central = replace(
        funding,
        event_at=funding.event_at - timedelta(minutes=5),
        decision_at=funding.decision_at - timedelta(minutes=5),
        state=FundingTailState.CENTRAL,
        indicative_rate_per_hour=Decimal("0"),
    )
    machine = observe_funding_episode_transitions(
        [central, funding],
        symbol=funding.symbol,
        decision_at=funding.decision_at,
    )
    assert machine.status is FundingEpisodeMachineStatus.EPISODE_ACTIVE
    assert len(machine.episode_starts) == 1
    return machine.episode_starts[0]


def complete_bearish_episode_inputs():
    mss, bars = confirmed_bearish_mss_window()
    fvg = observe_earliest_raid_to_mss_fvg(
        bars,
        mss=mss,
        decision_at=mss.confirmation_bar.available_at,
    )
    touch = retrace_bar(4, open_=99, high=105, low=97, close=99)
    rejection = observe_first_fvg_retrace_rejection(
        [bars[-1], touch],
        ownership=fvg,
        observed_through_event_at=touch.event_time,
        decision_at=touch.available_at,
    )
    entry_bar = retrace_bar(5, open_=98, high=101, low=96, close=100)
    entry = observe_next_contiguous_five_minute_open(
        [entry_bar],
        rejection=rejection,
        decision_at=entry_bar.available_at,
    )
    snapshot = instrument_snapshot(entry.reference_entry_at, tick_size=Decimal("0.1"))
    stop = observe_structural_stop(
        entry,
        rejection,
        [snapshot],
        venue="BINANCE_USDM",
        decision_at=entry.evidence_available_at,
    )
    target = owned_target_at(entry, stop, 70)
    payoff = observe_payoff_geometry_1x(
        entry,
        stop,
        target,
        decision_at=target.decision_at,
    )
    stress = observe_payoff_cost_stress(payoff, decision_at=payoff.decision_at)
    raid = FirstSwingRaidObservation(
        symbol="BTCUSDT",
        target=confirmed_high_target(),
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[0].event_time,
        decision_at=bars[0].available_at,
        status=FirstSwingRaidStatus.RAID_RECLAIMED,
        expected_bar_count=1,
        first_trade_through_bar=bars[0],
    )
    participation = tuple(
        QuoteVolumeParticipationObservation(
            symbol="BTCUSDT",
            event_at=bar.event_time,
            decision_at=bar.available_at,
            status=QuoteVolumeParticipationStatus.READY,
            baseline_bar_count=2016,
            required_bar_count=2017,
            quote_volume=Decimal("200") if index == 2 else Decimal("100"),
            threshold_90th=Decimal("150"),
            qualifies=index == 2,
        )
        for index, bar in enumerate(bars)
    )
    funding, oi = ready_episode_context(bars[0].event_time)
    return {
        "episode_start": canonical_episode_start(funding),
        "oi_buildup": oi,
        "decision_at": stress.decision_at,
        "raid": raid,
        "participation": participation,
        "mss": mss,
        "fvg": fvg,
        "rejection": rejection,
        "entry": entry,
        "stop": stop,
        "target": target,
        "payoff": payoff,
        "cost_stress": stress,
    }


def funding_state_at(
    template: FundingTailObservation,
    event_at: datetime,
    state: FundingTailState,
):
    rate = {
        FundingTailState.CENTRAL: Decimal("0"),
        FundingTailState.UPPER_TAIL: Decimal("0.001"),
        FundingTailState.LOWER_TAIL: Decimal("-0.001"),
    }[state]
    return replace(
        template,
        event_at=event_at,
        decision_at=event_at,
        state=state,
        indicative_rate_per_hour=rate,
    )


def test_funding_episode_machine_owns_only_first_contiguous_tail_transition() -> None:
    event_at = confirmed_high_target().confirmed_at
    template, _ = ready_episode_context(event_at)
    central = funding_state_at(
        template, event_at - timedelta(minutes=5), FundingTailState.CENTRAL
    )
    first_tail = funding_state_at(template, event_at, FundingTailState.UPPER_TAIL)
    repeated_tail = funding_state_at(
        template, event_at + timedelta(minutes=5), FundingTailState.UPPER_TAIL
    )

    result = observe_funding_episode_transitions(
        [central, first_tail, repeated_tail],
        symbol="BTCUSDT",
        decision_at=repeated_tail.decision_at,
    )

    assert result.status is FundingEpisodeMachineStatus.EPISODE_ACTIVE
    assert len(result.episode_starts) == 1
    assert result.active_episode == result.episode_starts[0]
    assert result.active_episode.funding_tail == first_tail
    assert result.suppressed_tail_observation_count == 1
    assert result.active_episode.prior_state is FundingTailState.CENTRAL
    assert observe_funding_episode_transitions(
        [repeated_tail, first_tail, central],
        symbol="BTCUSDT",
        decision_at=repeated_tail.decision_at,
    ) == result


def test_funding_episode_machine_gap_cannot_invent_first_transition() -> None:
    event_at = confirmed_high_target().confirmed_at
    template, _ = ready_episode_context(event_at)
    central = funding_state_at(template, event_at, FundingTailState.CENTRAL)
    gapped_tail = funding_state_at(
        template, event_at + timedelta(minutes=10), FundingTailState.UPPER_TAIL
    )
    new_central = funding_state_at(
        template, event_at + timedelta(minutes=15), FundingTailState.CENTRAL
    )
    valid_tail = funding_state_at(
        template, event_at + timedelta(minutes=20), FundingTailState.UPPER_TAIL
    )

    result = observe_funding_episode_transitions(
        [central, gapped_tail, new_central, valid_tail],
        symbol="BTCUSDT",
        decision_at=valid_tail.decision_at,
    )

    assert len(result.episode_starts) == 1
    assert result.episode_starts[0].funding_tail == valid_tail
    assert result.continuity_break_count == 1
    assert result.suppressed_tail_observation_count == 1


def test_funding_episode_machine_requires_settled_reset_after_terminal() -> None:
    inputs = complete_bearish_episode_inputs()
    terminal = assemble_crowding_episode_lifecycle(**inputs)
    start = inputs["episode_start"]
    template = start.funding_tail
    central = funding_state_at(
        template,
        start.funding_tail.event_at - timedelta(minutes=5),
        FundingTailState.CENTRAL,
    )
    blocked_tail = funding_state_at(
        template,
        terminal.terminal_at + timedelta(minutes=5),
        FundingTailState.UPPER_TAIL,
    )
    reset = FundingEpisodeResetObservation(
        symbol="BTCUSDT",
        settlement_at=terminal.terminal_at + timedelta(minutes=10),
        available_at=terminal.terminal_at + timedelta(minutes=10),
        state=FundingTailState.CENTRAL,
    )
    rearmed_tail = funding_state_at(
        template,
        reset.settlement_at + timedelta(minutes=5),
        FundingTailState.UPPER_TAIL,
    )

    blocked = observe_funding_episode_transitions(
        [central, start.funding_tail, blocked_tail],
        symbol="BTCUSDT",
        decision_at=blocked_tail.decision_at,
        terminal_lifecycles=[terminal],
    )
    rearmed = observe_funding_episode_transitions(
        [central, start.funding_tail, blocked_tail, rearmed_tail],
        symbol="BTCUSDT",
        decision_at=rearmed_tail.decision_at,
        resets=[reset],
        terminal_lifecycles=[terminal],
    )

    assert blocked.status is FundingEpisodeMachineStatus.AWAITING_SETTLED_CENTRAL_RESET
    assert len(blocked.episode_starts) == 1
    assert blocked.suppressed_tail_observation_count == 1
    assert len(rearmed.episode_starts) == 2
    assert rearmed.active_episode == rearmed.episode_starts[1]
    assert rearmed.last_reset_available_at == reset.available_at


def test_funding_episode_machine_expiry_precedes_same_time_reset() -> None:
    event_at = confirmed_high_target().confirmed_at
    template, _ = ready_episode_context(event_at)
    central = funding_state_at(
        template, event_at - timedelta(minutes=5), FundingTailState.CENTRAL
    )
    tail = funding_state_at(template, event_at, FundingTailState.UPPER_TAIL)
    expiry = event_at + timedelta(hours=24)
    same_time_reset = FundingEpisodeResetObservation(
        symbol="BTCUSDT",
        settlement_at=expiry,
        available_at=expiry,
        state=FundingTailState.CENTRAL,
    )

    result = observe_funding_episode_transitions(
        [central, tail],
        symbol="BTCUSDT",
        decision_at=expiry,
        resets=[same_time_reset],
    )

    assert result.status is FundingEpisodeMachineStatus.AWAITING_SETTLED_CENTRAL_RESET
    assert result.terminations[0].reason is FundingEpisodeTerminationReason.MAXIMUM_24H_EPISODE_EXPIRED
    assert result.active_episode is None


def test_funding_episode_machine_dedup_and_future_suffix_are_causal() -> None:
    event_at = confirmed_high_target().confirmed_at
    template, _ = ready_episode_context(event_at)
    central = funding_state_at(
        template, event_at - timedelta(minutes=5), FundingTailState.CENTRAL
    )
    tail = funding_state_at(template, event_at, FundingTailState.UPPER_TAIL)
    future = funding_state_at(
        template, event_at + timedelta(minutes=5), FundingTailState.LOWER_TAIL
    )

    result = observe_funding_episode_transitions(
        [central, central, tail, future],
        symbol="BTCUSDT",
        decision_at=tail.decision_at,
    )

    assert len(result.episode_starts) == 1
    assert result.exact_redelivery_count == 1
    assert result.future_suffix_ignored_count == 1
    conflicting = replace(central, state=FundingTailState.UPPER_TAIL)
    with pytest.raises(ValueError, match="conflicting funding states"):
        observe_funding_episode_transitions(
            [central, conflicting],
            symbol="BTCUSDT",
            decision_at=tail.decision_at,
        )
    late_central = replace(central, decision_at=tail.decision_at + timedelta(minutes=1))
    late_result = observe_funding_episode_transitions(
        [late_central, tail],
        symbol="BTCUSDT",
        decision_at=late_central.decision_at,
    )
    assert late_result.episode_starts == ()
    assert late_result.continuity_break_count == 1


def test_episode_lifecycle_binds_complete_chain_and_emits_one_plan() -> None:
    inputs = complete_bearish_episode_inputs()

    result = assemble_crowding_episode_lifecycle(**inputs)

    assert result.status is CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN
    assert result.stage == "PAYOFF"
    assert result.terminal is True
    assert result.reference_plan_count == 1
    assert result.maximum_plans_per_episode == 1
    assert result.payoff == inputs["payoff"]
    assert result.cost_stress == inputs["cost_stress"]
    assert result.episode_key.endswith("|UPPER_TAIL")
    assert result.funding_or_path_outcome_read is False
    assert result.observation_only is True


def test_episode_lifecycle_preserves_earlier_plan_after_later_expiry() -> None:
    inputs = complete_bearish_episode_inputs()
    inputs["decision_at"] = inputs["episode_start"].episode_started_at + timedelta(hours=25)

    result = assemble_crowding_episode_lifecycle(**inputs)

    assert result.status is CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN
    assert result.terminal_at == inputs["payoff"].decision_at


def test_episode_lifecycle_attributes_non_reclaim_and_participation_failure() -> None:
    mss, bars = confirmed_bearish_mss_window()
    funding, oi = ready_episode_context(bars[0].event_time)
    episode_start = canonical_episode_start(funding)
    failed_raid = FirstSwingRaidObservation(
        symbol="BTCUSDT",
        target=confirmed_high_target(),
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[0].event_time,
        decision_at=bars[0].available_at,
        status=FirstSwingRaidStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED,
        expected_bar_count=1,
        first_trade_through_bar=bars[0],
    )
    non_reclaim = assemble_crowding_episode_lifecycle(
        episode_start=episode_start,
        oi_buildup=oi,
        decision_at=failed_raid.decision_at,
        raid=failed_raid,
    )
    raid = replace(failed_raid, status=FirstSwingRaidStatus.RAID_RECLAIMED)
    participation = tuple(
        QuoteVolumeParticipationObservation(
            symbol="BTCUSDT",
            event_at=bar.event_time,
            decision_at=bar.available_at,
            status=QuoteVolumeParticipationStatus.READY,
            baseline_bar_count=2016,
            required_bar_count=2017,
            quote_volume=Decimal("100"),
            threshold_90th=Decimal("150"),
            qualifies=False,
        )
        for bar in bars
    )
    no_participation = assemble_crowding_episode_lifecycle(
        episode_start=episode_start,
        oi_buildup=oi,
        decision_at=mss.decision_at,
        raid=raid,
        participation=participation,
        mss=mss,
    )

    assert non_reclaim.status is CrowdingEpisodeLifecycleStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED
    assert non_reclaim.reference_plan_count == 0
    assert no_participation.status is CrowdingEpisodeLifecycleStatus.PARTICIPATION_NOT_CONFIRMED
    assert no_participation.stage == "PARTICIPATION"


def test_episode_lifecycle_data_precedence_and_expiry_are_deterministic() -> None:
    event_at = confirmed_high_target().confirmed_at
    funding, oi = ready_episode_context(event_at)
    episode_start = canonical_episode_start(funding)
    unavailable = replace(
        oi,
        status=OIBuildupStatus.HISTORY_CONTINUITY_UNAVAILABLE,
        qualifies=None,
    )
    result = assemble_crowding_episode_lifecycle(
        episode_start=episode_start,
        oi_buildup=unavailable,
        decision_at=event_at,
        funding_reset=FundingEpisodeResetObservation(
            symbol="BTCUSDT",
            settlement_at=event_at,
            available_at=event_at,
            state=FundingTailState.CENTRAL,
        ),
    )
    expired = assemble_crowding_episode_lifecycle(
        episode_start=episode_start,
        oi_buildup=oi,
        decision_at=event_at + timedelta(hours=24),
    )

    assert result.status is CrowdingEpisodeLifecycleStatus.REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT
    assert result.reason_code == OIBuildupStatus.HISTORY_CONTINUITY_UNAVAILABLE.value
    assert expired.status is CrowdingEpisodeLifecycleStatus.FUNDING_EPISODE_EXPIRED_OR_RESET
    assert expired.terminal_at == event_at + timedelta(hours=24)


def test_episode_lifecycle_rejects_broken_chain_and_future_evidence() -> None:
    inputs = complete_bearish_episode_inputs()
    with pytest.raises(ValueError, match="central-to-tail"):
        assemble_crowding_episode_lifecycle(
            **{
                **inputs,
                "episode_start": replace(
                    inputs["episode_start"],
                    prior_state=FundingTailState.UPPER_TAIL,
                ),
            },
        )
    invalid_reset = FundingEpisodeResetObservation(
        symbol="BTCUSDT",
        settlement_at=inputs["episode_start"].episode_started_at,
        available_at=inputs["episode_start"].episode_started_at,
        state=FundingTailState.UPPER_TAIL,
    )
    with pytest.raises(ValueError, match="complete central settlement"):
        assemble_crowding_episode_lifecycle(
            **{**inputs, "funding_reset": invalid_reset},
        )
    early_reset = FundingEpisodeResetObservation(
        symbol="BTCUSDT",
        settlement_at=inputs["mss"].decision_at,
        available_at=inputs["mss"].decision_at,
        state=FundingTailState.CENTRAL,
    )
    with pytest.raises(ValueError, match="postdate funding terminality"):
        assemble_crowding_episode_lifecycle(
            **{**inputs, "funding_reset": early_reset},
        )
    with pytest.raises(ValueError, match="participation"):
        assemble_crowding_episode_lifecycle(
            **{**inputs, "participation": ()},
        )
    unqualified_oi = replace(inputs["oi_buildup"], qualifies=False)
    with pytest.raises(ValueError, match="qualifying contract-OI"):
        assemble_crowding_episode_lifecycle(
            **{**inputs, "oi_buildup": unqualified_oi},
        )
    future_oi = replace(
        inputs["oi_buildup"],
        decision_at=inputs["decision_at"] + timedelta(seconds=1),
    )
    with pytest.raises(ValueError, match="future component"):
        assemble_crowding_episode_lifecycle(
            **{**inputs, "oi_buildup": future_oi},
        )


def test_episode_lifecycle_dedup_collapses_redelivery_and_rejects_conflict() -> None:
    result = assemble_crowding_episode_lifecycle(**complete_bearish_episode_inputs())

    assert deduplicate_crowding_episode_lifecycles([result, result]) == (result,)
    with pytest.raises(ValueError, match="conflicting lifecycle"):
        deduplicate_crowding_episode_lifecycles(
            [result, replace(result, reason_code="REWRITTEN")]
        )
    with pytest.raises(ValueError, match="only terminal"):
        deduplicate_crowding_episode_lifecycles(
            [replace(result, terminal=False, terminal_at=None)]
        )


def test_episode_lifecycle_is_invariant_to_upstream_future_suffix() -> None:
    target = confirmed_high_target()
    bars = [raid_bar(0, high=109, low=107, close=108)]
    future = raid_bar(1, high=999, low=1, close=500)
    first_raid = observe_first_five_minute_swing_raid(
        bars,
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[0].event_time,
        decision_at=bars[0].available_at,
    )
    suffix_raid = observe_first_five_minute_swing_raid(
        [*bars, future],
        target=target,
        episode_started_at=bars[0].event_time,
        observed_through_event_at=bars[0].event_time,
        decision_at=bars[0].available_at,
    )
    funding, oi = ready_episode_context(bars[0].event_time)
    common = {
        "episode_start": canonical_episode_start(funding),
        "oi_buildup": oi,
        "decision_at": bars[0].available_at,
    }

    assert first_raid == suffix_raid
    assert assemble_crowding_episode_lifecycle(
        **common, raid=first_raid
    ) == assemble_crowding_episode_lifecycle(**common, raid=suffix_raid)
