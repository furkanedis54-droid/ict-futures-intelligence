from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    HTFSignalProvenance,
    MarketTrend,
    PlaybookClassificationReason,
    PlaybookFamily,
    SignalSide,
    StructureBreakType,
    TradeSignal,
    trade_signal_id,
)
from engine.strategy import HTFPlaybookClassifier


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def setup(side=SignalSide.BUY, direction=MarketTrend.BULLISH):
    candle = Candlestick(
        "BTCUSDT", "1h", START, START + timedelta(hours=1),
        100.0, 102.0, 99.0, 101.0, 10.0,
    )
    signal = TradeSignal(
        "BTCUSDT", "1h", side, 100.0,
        90.0 if side is SignalSide.BUY else 110.0,
        120.0 if side is SignalSide.BUY else 80.0,
        2.0, candle, candle.available_at,
    )
    provenance = HTFSignalProvenance(
        signal_id=trade_signal_id(signal), candidate_ref="candidate",
        sweep_confirmed_at=START - timedelta(hours=8),
        mss_confirmed_at=START - timedelta(hours=4),
        entry_created_at=signal.created_at,
        daily_direction_at_sweep=direction,
        daily_break_type_at_sweep=StructureBreakType.BOS,
        daily_break_confirmed_at_sweep=START - timedelta(days=1),
        daily_direction_at_entry=direction,
        daily_break_type_at_entry=StructureBreakType.BOS,
        daily_break_confirmed_at_entry=START - timedelta(days=1),
        daily_trend_aligned_at_sweep=direction is MarketTrend.BULLISH,
        daily_trend_aligned_at_entry=direction is MarketTrend.BULLISH,
        daily_location_aligned_at_sweep=False,
        sweep_reclaim_ratio=0.5, policy_version="test",
    )
    return signal, provenance


def test_aligned_daily_structure_is_trend_continuation() -> None:
    signal, provenance = setup()
    result = HTFPlaybookClassifier().classify(signal, provenance)
    assert result.family is PlaybookFamily.TREND_CONTINUATION
    assert result.reason is PlaybookClassificationReason.DAILY_STRUCTURE_ALIGNED


def test_opposed_daily_structure_is_htf_liquidity_reversal() -> None:
    signal, provenance = setup(direction=MarketTrend.BEARISH)
    result = HTFPlaybookClassifier().classify(signal, provenance)
    assert result.family is PlaybookFamily.HTF_LIQUIDITY_REVERSAL
    assert result.reason is PlaybookClassificationReason.DAILY_STRUCTURE_OPPOSED


def test_sell_alignment_is_directionally_symmetric() -> None:
    signal, provenance = setup(
        side=SignalSide.SELL, direction=MarketTrend.BEARISH
    )
    result = HTFPlaybookClassifier().classify(signal, provenance)
    assert result.family is PlaybookFamily.TREND_CONTINUATION


def test_missing_daily_structure_is_explicitly_unclassified() -> None:
    signal, provenance = setup()
    provenance = replace(
        provenance,
        daily_direction_at_sweep=None,
        daily_break_type_at_sweep=None,
        daily_break_confirmed_at_sweep=None,
    )
    result = HTFPlaybookClassifier().classify(signal, provenance)
    assert result.family is PlaybookFamily.UNCLASSIFIED
    assert result.reason is PlaybookClassificationReason.DAILY_STRUCTURE_UNAVAILABLE


def test_signal_and_provenance_must_match() -> None:
    signal, provenance = setup()
    with pytest.raises(ValueError, match="identities do not match"):
        HTFPlaybookClassifier().classify(
            signal, replace(provenance, signal_id="different")
        )
