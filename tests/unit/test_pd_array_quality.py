from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from core.domain import (
    BreakerType,
    Candlestick,
    DailyValueLocation,
    FVGBodyBand,
    FVGType,
    FVGWidthBand,
    FairValueGap,
    OBType,
    SignalSide,
    SwingPoint,
    SwingType,
    TradeSignal,
)
from features import PDArrayQualityAnnotator


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(index, *, open_price=None, close=None):
    event = START + timedelta(hours=index)
    open_value = 100.0 + index if open_price is None else open_price
    close_value = open_value + 1.0 if close is None else close
    return Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        open_value, max(open_value, close_value) + 1.0,
        min(open_value, close_value) - 1.0, close_value, 10.0,
    )


def fixtures():
    hourly = [candle(index) for index in range(21)]
    middle = candle(21, open_price=100.0, close=106.0)
    publication = candle(22, open_price=107.0, close=108.0)
    confirmation = candle(23, open_price=104.0, close=106.0)
    hourly.extend([middle, publication, confirmation])
    gap = FairValueGap(
        "BTCUSDT", "1h", FVGType.BULLISH,
        105.0, 104.0, publication.available_at,
    )
    base = TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        105.0, 90.0, 150.0, 3.0,
        publication, publication.available_at,
    )
    confirmed = TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        106.0, 90.0, 150.0, 2.75,
        confirmation, confirmation.available_at,
    )
    swings = [
        SwingPoint(
            "BTCUSDT", "1d", SwingType.SWING_LOW, 80.0,
            START - timedelta(days=4), START - timedelta(days=2), 1,
        ),
        SwingPoint(
            "BTCUSDT", "1d", SwingType.SWING_HIGH, 140.0,
            START - timedelta(days=3), START - timedelta(days=1), 2,
        ),
    ]
    ob = SimpleNamespace(
        symbol="BTCUSDT", timeframe="1h", ob_type=OBType.BULLISH,
        low_price=104.0, high_price=108.0,
        created_at=publication.available_at,
        resolved_at=confirmation.available_at + timedelta(hours=1),
    )
    breaker = SimpleNamespace(
        symbol="BTCUSDT", timeframe="1h", breaker_type=BreakerType.BULLISH,
        low_price=104.0, high_price=108.0,
        created_at=publication.available_at,
        resolved_at=confirmation.available_at - timedelta(minutes=1),
    )
    return hourly, gap, base, confirmed, swings, ob, breaker


def test_pd_array_observation_is_point_in_time_and_separates_labels() -> None:
    hourly, gap, base, confirmed, swings, ob, breaker = fixtures()

    result = PDArrayQualityAnnotator().observe(
        base, confirmed, hourly, swings, [gap], [ob], [breaker]
    )

    assert result.daily_value_location is DailyValueLocation.ALIGNED
    assert result.daily_range_position == (106.0 - 80.0) / (140.0 - 80.0)
    assert result.fvg_width_atr20 is not None
    assert result.fvg_width_band in {
        FVGWidthBand.NARROW, FVGWidthBand.BALANCED, FVGWidthBand.WIDE
    }
    assert result.fvg_middle_body_fraction == 0.75
    assert result.fvg_body_band is FVGBodyBand.MODERATE
    assert result.aligned_active_ob_overlap is True
    assert result.aligned_active_breaker_overlap is False


def test_future_suffix_cannot_change_existing_quality_observation() -> None:
    hourly, gap, base, confirmed, swings, ob, breaker = fixtures()
    annotator = PDArrayQualityAnnotator()
    first = annotator.observe(
        base, confirmed, hourly, swings, [gap], [ob], [breaker]
    )
    future_swing = SwingPoint(
        "BTCUSDT", "1d", SwingType.SWING_HIGH, 300.0,
        confirmed.created_at + timedelta(hours=1),
        confirmed.created_at + timedelta(hours=3), 3,
    )
    later = annotator.observe(
        base,
        confirmed,
        hourly + [candle(30)],
        swings + [future_swing],
        [gap],
        [ob],
        [breaker],
    )

    assert first == later


def test_missing_source_context_is_explicit_not_zero() -> None:
    hourly, _, base, confirmed, _, _, _ = fixtures()

    result = PDArrayQualityAnnotator().observe(
        base, confirmed, hourly, [], [], [], []
    )

    assert result.daily_value_location is DailyValueLocation.UNAVAILABLE
    assert result.daily_range_position is None
    assert result.fvg_width_band is FVGWidthBand.UNAVAILABLE
    assert result.fvg_body_band is FVGBodyBand.UNAVAILABLE
