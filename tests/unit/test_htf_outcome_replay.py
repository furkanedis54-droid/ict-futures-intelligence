from datetime import datetime, timedelta, timezone

from core.domain import Candlestick, HTFReplayOutcome, SignalSide, TradeSignal
from engine.backtest import HTFOutcomeReplayer


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(index: int, *, high: float, low: float, close: float) -> Candlestick:
    event = START + timedelta(hours=index)
    return Candlestick(
        "BTCUSDT", "1h", event, event + timedelta(hours=1),
        close, high, low, close, 1.0,
    )


def signal() -> TradeSignal:
    trigger = candle(0, high=111.0, low=104.0, close=108.0)
    return TradeSignal(
        "BTCUSDT", "1h", SignalSide.BUY,
        100.0, 90.0, 120.0, 2.0,
        trigger, trigger.available_at,
        htf_trend_aligned=False,
        htf_key_zone_aligned=True,
    )


def test_unfilled_limit_expires_without_realized_r() -> None:
    candles = [candle(index, high=110.0, low=101.0, close=105.0) for index in range(1, 27)]

    result = HTFOutcomeReplayer().replay(signal(), candles)

    assert result.outcome is HTFReplayOutcome.EXPIRED_UNFILLED
    assert result.opened_at is None
    assert result.net_r is None


def test_entry_bar_stop_is_conservatively_realized_as_loss() -> None:
    result = HTFOutcomeReplayer().replay(
        signal(),
        [candle(1, high=105.0, low=89.0, close=95.0)],
    )

    assert result.outcome is HTFReplayOutcome.ENTRY_BAR_STOP_AMBIGUITY
    assert result.gross_r == -1.0
    assert result.net_r < -1.0


def test_filled_limit_reaches_structural_target_net_of_fees() -> None:
    result = HTFOutcomeReplayer().replay(
        signal(),
        [
            candle(1, high=105.0, low=99.0, close=102.0),
            candle(2, high=121.0, low=98.0, close=119.0),
        ],
    )

    assert result.outcome is HTFReplayOutcome.TAKE_PROFIT
    assert result.gross_r == 2.0
    assert 0 < result.fees_r < 0.1
    assert result.net_r < 2.0


def test_pre_signal_candle_cannot_fill_order() -> None:
    future = candle(1, high=110.0, low=101.0, close=105.0)
    result = HTFOutcomeReplayer().replay(
        signal(),
        [candle(-1, high=101.0, low=89.0, close=95.0), future],
    )

    assert result.outcome is HTFReplayOutcome.CENSORED_UNFILLED_END_OF_DATA


def test_breakeven_activates_only_after_threshold_candle_closes() -> None:
    candles = [
        candle(1, high=105.0, low=99.0, close=102.0),
        candle(2, high=111.0, low=95.0, close=108.0),
        candle(3, high=109.0, low=99.0, close=101.0),
    ]

    result = HTFOutcomeReplayer(breakeven_activation_r=1.0).replay(
        signal(), candles
    )

    assert result.outcome is HTFReplayOutcome.BREAKEVEN_STOP
    assert result.gross_r == 0.0
    assert result.net_r < 0.0


def test_threshold_candle_cannot_retroactively_apply_breakeven() -> None:
    candles = [
        candle(1, high=105.0, low=99.0, close=102.0),
        candle(2, high=111.0, low=89.0, close=95.0),
    ]

    result = HTFOutcomeReplayer(breakeven_activation_r=1.0).replay(
        signal(), candles
    )

    assert result.outcome is HTFReplayOutcome.STOP_LOSS


def test_market_entry_fills_at_signal_close_without_waiting_for_retrace() -> None:
    result = HTFOutcomeReplayer(entry_mode="MARKET_AT_SIGNAL").replay(
        signal(),
        [candle(1, high=121.0, low=101.0, close=119.0)],
    )

    assert result.opened_at == signal().created_at
    assert result.outcome is HTFReplayOutcome.TAKE_PROFIT
