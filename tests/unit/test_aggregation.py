from dataclasses import replace
from datetime import datetime, timedelta, timezone

from core.domain import Candlestick
from data.aggregation import TimeframeAggregator


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)


def hourly_candle(
    hour: int,
    *,
    open_price: float,
    high: float,
    low: float,
    close: float,
    volume: float,
) -> Candlestick:
    event_time = START + timedelta(hours=hour)
    return Candlestick(
        symbol="BTCUSDT",
        timeframe="1h",
        event_time=event_time,
        available_at=event_time + timedelta(hours=1),
        open=open_price,
        high=high,
        low=low,
        close=close,
        volume=volume,
    )


def four_hour_source() -> list[Candlestick]:
    return [
        hourly_candle(
            0, open_price=100.0, high=106.0, low=98.0, close=104.0, volume=10.0
        ),
        hourly_candle(
            1, open_price=104.0, high=110.0, low=102.0, close=108.0, volume=20.0
        ),
        hourly_candle(
            2, open_price=108.0, high=109.0, low=95.0, close=97.0, volume=30.0
        ),
        hourly_candle(
            3, open_price=97.0, high=112.0, low=96.0, close=111.0, volume=40.0
        ),
    ]


def test_four_hour_aggregation_from_four_hourly_candles() -> None:
    result = TimeframeAggregator().aggregate_candles(four_hour_source(), "4h")

    assert len(result) == 1
    assert result[0].timeframe == "4h"
    assert result[0].event_time == START


def test_aggregated_ohlcv_math() -> None:
    candle = TimeframeAggregator().aggregate_candles(
        four_hour_source(), "4h"
    )[0]

    assert candle.open == 100.0
    assert candle.high == 112.0
    assert candle.low == 95.0
    assert candle.close == 111.0
    assert candle.volume == 100.0


def test_aggregated_candle_is_available_only_at_last_base_candle_close() -> None:
    source = four_hour_source()

    candle = TimeframeAggregator().aggregate_candles(source, "4h")[0]

    assert candle.available_at == source[3].available_at
    assert candle.available_at == START + timedelta(hours=4)


def test_incomplete_period_is_omitted() -> None:
    result = TimeframeAggregator().aggregate_candles(
        four_hour_source()[:3], "4h"
    )

    assert result == []


def test_five_minute_aggregation_is_supported_for_intraday_research() -> None:
    start = START
    source = [
        Candlestick(
            symbol="BTCUSDT",
            timeframe="1m",
            event_time=start + timedelta(minutes=index),
            available_at=start + timedelta(minutes=index + 1),
            open=100.0 + index,
            high=101.0 + index,
            low=99.0 + index,
            close=100.5 + index,
            volume=1.0,
        )
        for index in range(5)
    ]

    result = TimeframeAggregator().aggregate_candles(source, "5m")

    assert len(result) == 1
    assert result[0].event_time == start
    assert result[0].available_at == start + timedelta(minutes=5)
    assert result[0].open == 100.0
    assert result[0].close == 104.5


def test_full_base_count_is_still_omitted_before_htf_close() -> None:
    source = four_hour_source()
    source[-1] = replace(
        source[-1], available_at=START + timedelta(hours=3, minutes=59)
    )

    result = TimeframeAggregator().aggregate_candles(source, "4h")

    assert result == []
