from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from core.domain import Candlestick, MarketTrend, SwingPoint, SwingType
from engine.strategy import HTFSwingStrategyEngine


START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def candle(
    *,
    timeframe: str = "4h",
    event_time: datetime = START,
    open_price: float = 101.0,
    close: float = 105.0,
) -> Candlestick:
    duration = timedelta(hours=4 if timeframe == "4h" else 1)
    return Candlestick(
        "BTCUSDT",
        timeframe,
        event_time,
        event_time + duration,
        open_price,
        112.0,
        95.0,
        close,
        1.0,
    )


def swing(swing_type: SwingType, price: float, bar_index: int) -> SwingPoint:
    event_time = START - timedelta(hours=12 - bar_index)
    return SwingPoint(
        "BTCUSDT",
        "4h",
        swing_type,
        price,
        event_time,
        event_time + timedelta(hours=4),
        bar_index,
    )


def test_overlapping_htf_levels_resolve_by_closed_candle_direction() -> None:
    # Deliberately inverted active levels make both break predicates true.
    # The bullish candle must yield one deterministic direction, not two breaks.
    swings = [
        swing(SwingType.SWING_HIGH, 100.0, 0),
        swing(SwingType.SWING_LOW, 110.0, 1),
    ]

    result = HTFSwingStrategyEngine._detect_htf_breaks([candle()], swings)

    assert len(result) == 1
    assert result[0].direction is MarketTrend.BULLISH
    assert result[0].broken_swing.swing_type is SwingType.SWING_HIGH


def test_htf_break_prefix_is_unchanged_by_future_candle() -> None:
    swings = [
        swing(SwingType.SWING_HIGH, 100.0, 0),
        swing(SwingType.SWING_LOW, 110.0, 1),
    ]
    first = candle()
    future = candle(
        event_time=START + timedelta(hours=4),
        open_price=108.0,
        close=96.0,
    )

    prefix = HTFSwingStrategyEngine._detect_htf_breaks([first], swings)
    extended = HTFSwingStrategyEngine._detect_htf_breaks([first, future], swings)

    assert extended[: len(prefix)] == prefix


def test_strategy_rejects_wrong_timeframe_before_detection() -> None:
    wrong_daily = [candle(timeframe="4h")]

    with pytest.raises(ValueError, match="expected 1d"):
        HTFSwingStrategyEngine().generate_signals(
            wrong_daily,
            [candle(timeframe="4h")],
            [candle(timeframe="1h")],
        )


def test_latest_entry_fast_path_requires_latest_utc_availability() -> None:
    hourly = [
        candle(timeframe="1h", event_time=START + timedelta(hours=index))
        for index in range(3)
    ]
    daily = [
        Candlestick(
            "BTCUSDT", "1d", START, START + timedelta(days=1),
            100.0, 112.0, 95.0, 105.0, 1.0,
        )
    ]
    with pytest.raises(ValueError, match="latest hourly availability"):
        HTFSwingStrategyEngine().generate_signals(
            daily,
            [candle(timeframe="4h")],
            hourly,
            new_entry_at=hourly[-2].available_at,
        )


def test_daily_context_mode_requires_explicit_boolean() -> None:
    with pytest.raises(TypeError, match="daily_context_is_hard_gate"):
        HTFSwingStrategyEngine(daily_context_is_hard_gate="false")


def test_sweep_reclaim_threshold_must_be_non_negative() -> None:
    with pytest.raises(ValueError, match="min_sweep_reclaim_ratio"):
        HTFSwingStrategyEngine(min_sweep_reclaim_ratio=-0.1)


@pytest.mark.parametrize(
    ("sweep_type", "low", "high", "close"),
    [
        ("SSL_SWEEP", 90.0, 106.0, 105.0),
        ("BSL_SWEEP", 94.0, 110.0, 95.0),
    ],
)
def test_sweep_reclaim_ratio_is_directionally_symmetric(
    sweep_type, low, high, close
) -> None:
    from core.domain import SweepType

    sweep = SimpleNamespace(
        sweep_type=SweepType(sweep_type),
        swept_level_price=100.0,
        sweeping_candle=SimpleNamespace(low=low, high=high, close=close),
    )

    assert HTFSwingStrategyEngine._sweep_reclaim_ratio(sweep) == pytest.approx(0.5)
