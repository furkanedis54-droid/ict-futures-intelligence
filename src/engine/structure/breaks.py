"""Close-confirmed BOS and MSS detection over confirmed swing levels."""

from typing import List

from core.domain import (
    Candlestick,
    MarketTrend,
    StructureBreak,
    StructureBreakType,
    SwingPoint,
    SwingType,
)
from data.validation import DataValidator


class StructureBreakDetector:
    """Track trend transitions without consulting unconfirmed swings."""

    def detect_breaks(
        self,
        candles: List[Candlestick],
        swings: List[SwingPoint],
        *,
        resolve_overlaps: bool = False,
    ) -> List[StructureBreak]:
        if not isinstance(resolve_overlaps, bool):
            raise TypeError("resolve_overlaps must be a bool")
        if not candles or not swings:
            return []

        validation = DataValidator().validate_candlesticks(candles)
        if not validation.is_valid:
            raise ValueError(f"invalid candle stream: {validation.error_type}")
        if any(
            current.available_at < previous.available_at
            for previous, current in zip(candles, candles[1:])
        ):
            raise ValueError("candle availability times must be chronological")

        symbol = candles[0].symbol
        timeframe = candles[0].timeframe
        if any(
            swing.symbol != symbol or swing.timeframe != timeframe
            for swing in swings
        ):
            raise ValueError("swings must match the candle stream")

        ordered_swings = sorted(
            swings,
            key=lambda swing: (
                swing.confirmed_at,
                swing.bar_index,
                swing.swing_type.value,
            ),
        )
        consumed: set[SwingPoint] = set()
        trend = MarketTrend.NEUTRAL
        breaks: List[StructureBreak] = []

        for candle in candles:
            confirmed = [
                swing
                for swing in ordered_swings
                if swing.confirmed_at <= candle.available_at
                and swing.event_time < candle.event_time
                and swing not in consumed
            ]
            latest_high = self._latest(confirmed, SwingType.SWING_HIGH)
            latest_low = self._latest(confirmed, SwingType.SWING_LOW)
            bullish_break = (
                latest_high is not None and candle.close > latest_high.price
            )
            bearish_break = (
                latest_low is not None and candle.close < latest_low.price
            )

            if bullish_break and bearish_break:
                if not resolve_overlaps:
                    raise ValueError("candle cannot break both active swing directions")
                if candle.close > candle.open:
                    bearish_break = False
                elif candle.close < candle.open:
                    bullish_break = False
                else:
                    continue
            if not bullish_break and not bearish_break:
                continue

            if bullish_break:
                broken_swing = latest_high
                direction = MarketTrend.BULLISH
            else:
                broken_swing = latest_low
                direction = MarketTrend.BEARISH
            if broken_swing is None:  # Narrow Optional for type checkers.
                continue

            break_type = (
                StructureBreakType.MSS
                if trend is not MarketTrend.NEUTRAL and trend is not direction
                else StructureBreakType.BOS
            )
            breaks.append(
                StructureBreak(
                    symbol=symbol,
                    timeframe=timeframe,
                    break_type=break_type,
                    direction=direction,
                    broken_swing=broken_swing,
                    breaking_candle=candle,
                    event_time=candle.event_time,
                    confirmed_at=candle.available_at,
                )
            )
            consumed.add(broken_swing)
            trend = direction

        return breaks

    @staticmethod
    def _latest(
        swings: List[SwingPoint], swing_type: SwingType
    ) -> SwingPoint | None:
        matching = [swing for swing in swings if swing.swing_type is swing_type]
        if not matching:
            return None
        return max(
            matching,
            key=lambda swing: (
                swing.bar_index,
                swing.event_time,
                swing.confirmed_at,
            ),
        )
