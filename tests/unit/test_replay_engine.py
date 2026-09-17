from datetime import datetime, timedelta, timezone

import pytest

from data.mock_provider import MockDataProvider
from data.replay import DeterministicReplayEngine


START = datetime(2026, 9, 17, 0, 0, tzinfo=timezone.utc)
END = START + timedelta(hours=6)


def make_engine(provider: MockDataProvider) -> DeterministicReplayEngine:
    return DeterministicReplayEngine(
        provider=provider,
        symbol="BTCUSDT",
        timeframe="1h",
        start_time=START,
        end_time=END,
    )


def test_stream_is_strictly_chronological() -> None:
    candles = list(make_engine(MockDataProvider()).stream())

    assert all(
        previous.event_time < current.event_time
        for previous, current in zip(candles, candles[1:])
    )


def test_stream_count_matches_provider_count() -> None:
    provider = MockDataProvider()
    expected = provider.get_historical_candles("BTCUSDT", "1h", START, END)

    replayed = list(make_engine(provider).stream())

    assert len(replayed) == len(expected)


def test_two_replays_of_same_interval_are_identical() -> None:
    provider = MockDataProvider()

    first = list(make_engine(provider).stream())
    second = list(make_engine(provider).stream())

    assert first == second


def test_stream_sorts_provider_output_before_replay() -> None:
    class ReverseMockProvider(MockDataProvider):
        def get_historical_candles(self, *args, **kwargs):
            return list(reversed(super().get_historical_candles(*args, **kwargs)))

    candles = list(make_engine(ReverseMockProvider()).stream())

    assert [candle.event_time for candle in candles] == sorted(
        candle.event_time for candle in candles
    )


def test_stream_rejects_duplicate_event_times() -> None:
    class DuplicateMockProvider(MockDataProvider):
        def get_historical_candles(self, *args, **kwargs):
            candles = super().get_historical_candles(*args, **kwargs)
            return [candles[0], candles[0], *candles[1:]]

    with pytest.raises(
        ValueError,
        match="Non-chronological event time detected in replay stream",
    ):
        list(make_engine(DuplicateMockProvider()).stream())
