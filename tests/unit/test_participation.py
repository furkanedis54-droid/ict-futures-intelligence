from datetime import datetime, timedelta, timezone

from core.domain import (
    Candlestick,
    HTFSignalProvenance,
    RelativeVolumeBand,
    SignalSide,
    TradeSignal,
    trade_signal_id,
)
from features import ParticipationAnnotator


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(index, timeframe, hours, volume):
    event = START + timedelta(hours=index * hours)
    return Candlestick(
        "BTCUSDT", timeframe, event, event + timedelta(hours=hours),
        100.0, 102.0, 99.0, 101.0, volume,
    )


def setup():
    four_hour = [candle(index, "4h", 4, 100.0) for index in range(20)]
    mss = candle(20, "4h", 4, 50.0)
    four_hour.append(mss)
    hourly = [candle(index, "1h", 1, 100.0) for index in range(86)]
    base_trigger = candle(84, "1h", 1, 100.0)
    base = TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        100.0, 90.0, 140.0, 4.0,
        base_trigger, base_trigger.available_at,
    )
    confirmation = candle(86, "1h", 1, 200.0)
    hourly.append(confirmation)
    confirmed = TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        101.0, 90.0, 140.0, 39.0 / 11.0,
        confirmation, confirmation.available_at,
    )
    provenance = HTFSignalProvenance(
        signal_id=trade_signal_id(base),
        candidate_ref="candidate",
        sweep_confirmed_at=START + timedelta(hours=80),
        mss_confirmed_at=mss.available_at,
        entry_created_at=base.created_at,
        daily_direction_at_sweep=None,
        daily_break_type_at_sweep=None,
        daily_break_confirmed_at_sweep=None,
        daily_direction_at_entry=None,
        daily_break_type_at_entry=None,
        daily_break_confirmed_at_entry=None,
        daily_trend_aligned_at_sweep=False,
        daily_trend_aligned_at_entry=False,
        daily_location_aligned_at_sweep=False,
        sweep_reclaim_ratio=0.5,
        policy_version="test",
    )
    return base, confirmed, four_hour, hourly, provenance


def test_relative_volume_uses_prior_same_timeframe_median() -> None:
    base, confirmed, four_hour, hourly, provenance = setup()

    result = ParticipationAnnotator().observe(
        base, confirmed, four_hour, hourly, provenance
    )

    assert result.mss_4h_relative_volume == 0.5
    assert result.mss_4h_band is RelativeVolumeBand.BELOW_CONTEXT
    assert result.confirmation_1h_relative_volume == 2.0
    assert result.confirmation_1h_band is RelativeVolumeBand.ELEVATED


def test_future_volume_suffix_cannot_change_observation() -> None:
    base, confirmed, four_hour, hourly, provenance = setup()
    annotator = ParticipationAnnotator()
    first = annotator.observe(base, confirmed, four_hour, hourly, provenance)
    future_4h = candle(30, "4h", 4, 1000000.0)
    future_1h = candle(100, "1h", 1, 1000000.0)

    later = annotator.observe(
        base, confirmed, four_hour + [future_4h], hourly + [future_1h], provenance
    )

    assert first == later


def test_short_context_is_explicitly_unavailable() -> None:
    base, confirmed, four_hour, hourly, provenance = setup()

    result = ParticipationAnnotator().observe(
        base, confirmed, four_hour[-5:], hourly[-5:], provenance
    )

    assert result.mss_4h_relative_volume is None
    assert result.mss_4h_band is RelativeVolumeBand.UNAVAILABLE
    assert result.confirmation_1h_relative_volume is None
    assert result.confirmation_1h_band is RelativeVolumeBand.UNAVAILABLE
