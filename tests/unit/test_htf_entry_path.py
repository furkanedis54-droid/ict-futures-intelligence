from datetime import datetime, timedelta, timezone

import pytest

from core.domain import Candlestick, HTFReplayOutcome, SignalSide, TradeSignal
from engine.backtest import HTFEntryPathAuditor, HTFOutcomeReplayer


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(index, high, low, close):
    event = START + timedelta(hours=index)
    return Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        close, high, low, close, 1.0,
    )


def signal():
    trigger = candle(0, 110.0, 104.0, 108.0)
    return TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        100.0, 90.0, 120.0, 2.0,
        trigger, trigger.available_at,
    )


def test_audit_uses_only_complete_bars_between_fill_and_exit() -> None:
    candles = [
        candle(1, 105.0, 99.0, 102.0),
        candle(2, 111.0, 96.0, 108.0),
        candle(3, 115.0, 89.0, 91.0),
    ]
    replay = HTFOutcomeReplayer().replay(signal(), candles)

    audit = HTFEntryPathAuditor().audit(signal(), replay, candles)

    assert replay.outcome is HTFReplayOutcome.STOP_LOSS
    assert audit.pre_exit_mfe_r == pytest.approx(1.1)
    assert audit.pre_exit_mae_r == pytest.approx(0.4)
    assert audit.reached_1r_before_exit
    # Exit-bar high is deliberately larger and must not inflate MFE.
    assert audit.pre_exit_mfe_r < 1.5


def test_entry_bar_stop_has_zero_claimed_excursion() -> None:
    candles = [candle(1, 115.0, 89.0, 92.0)]
    replay = HTFOutcomeReplayer().replay(signal(), candles)

    audit = HTFEntryPathAuditor().audit(signal(), replay, candles)

    assert replay.outcome is HTFReplayOutcome.ENTRY_BAR_STOP_AMBIGUITY
    assert audit.pre_exit_mfe_r == 0.0
    assert audit.pre_exit_mae_r == 0.0


def test_unfilled_signal_cannot_be_audited() -> None:
    candles = [candle(index, 110.0, 101.0, 105.0) for index in range(1, 27)]
    replay = HTFOutcomeReplayer().replay(signal(), candles)

    with pytest.raises(ValueError, match="filled signal"):
        HTFEntryPathAuditor().audit(signal(), replay, candles)
