"""System-level regression tests for causal market-data behavior."""

from datetime import datetime, timedelta, timezone

from data.aggregation import TimeframeAggregator
from data.mock_provider import MockDataProvider
from data.replay import DeterministicReplayEngine


START = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)


def test_replay_never_emits_future_time() -> None:
    engine = DeterministicReplayEngine(
        provider=MockDataProvider(),
        symbol="BTCUSDT",
        timeframe="1h",
        start_time=START,
        end_time=START + timedelta(hours=10),
    )

    for index, candle in enumerate(engine.stream(), start=1):
        current_simulation_time = START + timedelta(hours=index)
        assert candle.event_time <= current_simulation_time
        assert candle.available_at <= current_simulation_time


def test_htf_aggregation_leakage_prevention() -> None:
    provider = MockDataProvider()
    aggregator = TimeframeAggregator()

    candles_available_at_03 = provider.get_historical_candles(
        "BTCUSDT", "1h", START, START + timedelta(hours=3)
    )
    assert all(
        candle.available_at <= START + timedelta(hours=3)
        for candle in candles_available_at_03
    )
    assert aggregator.aggregate_candles(candles_available_at_03, "4h") == []

    candles_available_at_04 = provider.get_historical_candles(
        "BTCUSDT", "1h", START, START + timedelta(hours=4)
    )
    aggregated = aggregator.aggregate_candles(candles_available_at_04, "4h")

    assert len(aggregated) == 1
    assert aggregated[0].event_time == START
    assert aggregated[0].available_at == START + timedelta(hours=4)


def test_data_truncation_invariance() -> None:
    provider = MockDataProvider()
    aggregator = TimeframeAggregator()
    full_dataset = provider.get_historical_candles(
        "BTCUSDT", "1h", START, START + timedelta(hours=1_000)
    )
    cutoff = START + timedelta(hours=900)

    outputs_from_full_data = [
        candle
        for candle in aggregator.aggregate_candles(full_dataset, "4h")
        if candle.available_at <= cutoff
    ]
    outputs_from_truncated_data = aggregator.aggregate_candles(
        full_dataset[:900], "4h"
    )

    assert len(outputs_from_truncated_data) == 225
    assert outputs_from_full_data == outputs_from_truncated_data
