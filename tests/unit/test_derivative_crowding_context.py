from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from core.domain import MarketTrend
from features.derivative_crowding_context import (
    BTCRegimeContextObservation,
    CausalCandidateFact,
    CausalRegimeFact,
    CausalScalar,
    DescriptiveMetricStatus,
    PriceOIQuadrant,
    observe_btc_regime_context,
    observe_candidate_cluster,
    observe_price_oi_quadrant,
    observe_robust_funding_z,
    observe_volume_sma_ratio,
)


UTC = timezone.utc
START = datetime(2026, 1, 1, tzinfo=UTC)


def scalar(index: int, value: str, *, minutes: int = 5) -> CausalScalar:
    event_at = START + timedelta(minutes=index * minutes)
    return CausalScalar(
        symbol="ETHUSDT",
        event_at=event_at,
        available_at=event_at + timedelta(seconds=1),
        value=Decimal(value),
    )


def test_robust_funding_z_is_past_only_and_zero_dispersion_is_visible() -> None:
    history = [scalar(index, str(index + 1)) for index in range(5)]
    current = scalar(5, "10")
    result = observe_robust_funding_z(
        current, history, decision_at=current.available_at,
        required_history_count=5,
    )
    assert result.status is DescriptiveMetricStatus.READY
    assert result.median == Decimal(3)
    assert result.median_absolute_deviation == Decimal(1)
    assert result.robust_z == Decimal("4.7214282513725719")
    future = scalar(6, "-1000")
    assert observe_robust_funding_z(
        current, [*history, future], decision_at=current.available_at,
        required_history_count=5,
    ) == result

    flat = [scalar(index, "1") for index in range(5)]
    zero = observe_robust_funding_z(
        current, flat, decision_at=current.available_at,
        required_history_count=5,
    )
    assert zero.status is DescriptiveMetricStatus.ZERO_DISPERSION
    assert zero.robust_z is None


def test_volume_ratio_requires_exact_closed_past_window() -> None:
    history = [scalar(index, "10") for index in range(20)]
    current = scalar(20, "25")
    ready = observe_volume_sma_ratio(
        current, history, decision_at=current.available_at,
    )
    assert ready.status is DescriptiveMetricStatus.READY
    assert ready.past_only_sma == Decimal(10)
    assert ready.ratio == Decimal("2.5")

    missing = observe_volume_sma_ratio(
        current, history[1:], decision_at=current.available_at,
    )
    assert missing.status is DescriptiveMetricStatus.HISTORY_CONTINUITY_UNAVAILABLE


def test_price_oi_quadrant_uses_matching_one_hour_endpoints() -> None:
    prior_price = scalar(0, "100", minutes=60)
    current_price = scalar(1, "110", minutes=60)
    prior_oi = scalar(0, "1000", minutes=60)
    current_oi = scalar(1, "1200", minutes=60)
    result = observe_price_oi_quadrant(
        current_price=current_price,
        prior_price=prior_price,
        current_oi=current_oi,
        prior_oi=prior_oi,
        decision_at=current_oi.available_at,
    )
    assert result.status is DescriptiveMetricStatus.READY
    assert result.price_log_change > 0
    assert result.oi_log_change > 0
    assert result.quadrant is PriceOIQuadrant.PRICE_UP_OI_UP

    wrong_lag = CausalScalar(
        "ETHUSDT", START + timedelta(minutes=5),
        START + timedelta(minutes=5, seconds=1), Decimal("1000"),
    )
    unavailable = observe_price_oi_quadrant(
        current_price=current_price,
        prior_price=prior_price,
        current_oi=current_oi,
        prior_oi=wrong_lag,
        decision_at=current_oi.available_at,
    )
    assert unavailable.status is DescriptiveMetricStatus.HISTORY_CONTINUITY_UNAVAILABLE


def test_btc_context_excludes_future_or_late_regime_facts() -> None:
    facts = [
        CausalRegimeFact(
            "BTCUSDT", "4h", START, START + timedelta(minutes=1),
            MarketTrend.BULLISH,
        ),
        CausalRegimeFact(
            "BTCUSDT", "1d", START, START + timedelta(minutes=1),
            MarketTrend.BEARISH,
        ),
        CausalRegimeFact(
            "BTCUSDT", "1d", START + timedelta(days=1),
            START + timedelta(days=1, minutes=1), MarketTrend.BULLISH,
        ),
    ]
    result: BTCRegimeContextObservation = observe_btc_regime_context(
        facts,
        candidate_symbol="ETHUSDT",
        event_at=START + timedelta(hours=1),
        decision_at=START + timedelta(hours=1, minutes=1),
    )
    assert result.status is DescriptiveMetricStatus.READY
    assert result.trend_4h is MarketTrend.BULLISH
    assert result.trend_1d is MarketTrend.BEARISH
    assert result.context_conflict is True

    with pytest.raises(TypeError, match="MarketTrend"):
        CausalRegimeFact("BTCUSDT", "4h", START, START, "BULLISH")  # type: ignore[arg-type]


def test_candidate_cluster_is_trailing_causal_and_never_a_veto() -> None:
    subject = CausalCandidateFact(
        "a", "ETHUSDT", MarketTrend.BULLISH,
        START + timedelta(minutes=10), START + timedelta(minutes=10, seconds=1),
    )
    same = CausalCandidateFact(
        "b", "SOLUSDT", MarketTrend.BULLISH,
        START + timedelta(minutes=8), START + timedelta(minutes=8, seconds=1),
    )
    opposite = CausalCandidateFact(
        "c", "XRPUSDT", MarketTrend.BEARISH,
        START + timedelta(minutes=9), START + timedelta(minutes=9, seconds=1),
    )
    future = CausalCandidateFact(
        "d", "ADAUSDT", MarketTrend.BULLISH,
        START + timedelta(minutes=11), START + timedelta(minutes=11, seconds=1),
    )
    result = observe_candidate_cluster(
        subject, [subject, same, opposite, future],
        decision_at=subject.available_at,
    )
    assert result.unique_candidate_count == 3
    assert result.unique_symbol_count == 3
    assert result.same_direction_symbol_count == 2
    assert result.opposite_direction_symbol_count == 1
    assert result.observation_only is True

    with pytest.raises(ValueError, match="available by decision_at"):
        observe_candidate_cluster(
            future, [future], decision_at=subject.available_at,
        )

    with pytest.raises(TypeError, match="MarketTrend"):
        CausalCandidateFact("bad", "ETHUSDT", "LONG", START, START)  # type: ignore[arg-type]
