from datetime import datetime, timedelta, timezone

import pytest

from core.domain import (
    Candlestick,
    IntrabarOutcome,
    SignalSide,
    StopPathClass,
    TradeSignal,
)
from engine.backtest import IntrabarPathAuditor


START = datetime(2026, 9, 18, tzinfo=timezone.utc)


def candle(index: int, *, high: float, low: float, close: float = 100.0) -> Candlestick:
    event_time = START + timedelta(minutes=index)
    return Candlestick(
        "BTCUSDT",
        "1m",
        event_time,
        event_time + timedelta(minutes=1),
        close,
        high,
        low,
        close,
        10.0,
    )


def signal() -> TradeSignal:
    trigger = Candlestick(
        "BTCUSDT",
        "15m",
        START - timedelta(minutes=15),
        START,
        100.5,
        101.0,
        99.5,
        100.5,
        100.0,
    )
    return TradeSignal(
        "BTCUSDT",
        "15m",
        SignalSide.BUY,
        100.0,
        99.0,
        102.0,
        2.0,
        trigger,
        START,
    )


def test_same_one_minute_fill_and_stop_remains_explicitly_ambiguous() -> None:
    audit = IntrabarPathAuditor().audit(
        signal(),
        [candle(0, high=100.5, low=98.9)],
        signal_id="signal-1",
    )

    assert audit.outcome is IntrabarOutcome.ENTRY_BAR_STOP_AMBIGUITY
    assert audit.path_class is StopPathClass.UNRESOLVED_INTRAMINUTE
    assert audit.minutes_to_exit == 0


def test_fast_stop_without_mfe_is_classified_as_entry_timing_failure() -> None:
    audit = IntrabarPathAuditor().audit(
        signal(),
        [
            candle(0, high=100.2, low=99.5),
            candle(1, high=100.3, low=98.9),
        ],
        signal_id="signal-2",
    )

    assert audit.outcome is IntrabarOutcome.STOP_LOSS
    assert audit.path_class is StopPathClass.FAST_STOP_NO_MFE
    assert audit.pre_exit_mfe_r == pytest.approx(0.2)
    assert audit.mae_r > 1.0


def test_stop_after_one_r_mfe_is_separated_from_entry_quality_failure() -> None:
    candles = [
        candle(0, high=100.2, low=99.5),
        candle(1, high=101.2, low=99.8),
    ]
    candles.extend(
        candle(index, high=100.8, low=99.4)
        for index in range(2, 20)
    )
    candles.append(candle(20, high=100.2, low=98.9))

    audit = IntrabarPathAuditor().audit(
        signal(), candles, signal_id="signal-3"
    )

    assert audit.path_class is StopPathClass.STOP_AFTER_USEFUL_MFE
    assert audit.pre_exit_mfe_r == pytest.approx(1.2)
    assert audit.minutes_to_exit == 20


def test_target_seen_before_entry_is_attributed_without_credit() -> None:
    audit = IntrabarPathAuditor().audit(
        signal(),
        [
            candle(0, high=102.2, low=100.5, close=101.0),
            candle(1, high=100.4, low=99.8),
            candle(2, high=102.1, low=100.1, close=102.0),
        ],
        signal_id="signal-4",
    )

    assert audit.target_seen_before_entry is True
    assert audit.outcome is IntrabarOutcome.STRUCTURAL_TARGET
    assert audit.path_class is StopPathClass.TARGET_REACHED
    assert audit.minutes_to_entry == 2


def test_future_suffix_cannot_change_a_completed_intrabar_audit() -> None:
    prefix = [
        candle(0, high=100.2, low=99.5),
        candle(1, high=100.3, low=98.9),
    ]
    auditor = IntrabarPathAuditor()

    before = auditor.audit(signal(), prefix, signal_id="signal-5")
    after = auditor.audit(
        signal(),
        prefix + [candle(2, high=110.0, low=90.0)],
        signal_id="signal-5",
    )

    assert before == after
