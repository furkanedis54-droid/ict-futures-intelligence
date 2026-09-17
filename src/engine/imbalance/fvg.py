"""Causal Fair Value Gap detection and point-in-time mitigation state."""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import List, Optional

from core.domain import Candlestick, FVGStatus, FVGType, FairValueGap
from data.validation import DataValidator


class FVGDetector:
    """Detect FVGs at bar-three close and evaluate only later closed bars."""

    def detect_fvgs(
        self,
        candles: List[Candlestick],
        as_of: Optional[datetime] = None,
    ) -> List[FairValueGap]:
        if as_of is not None:
            self._require_utc(as_of, "as_of")
        eligible = [
            candle
            for candle in candles
            if as_of is None or candle.available_at <= as_of
        ]
        if len(eligible) < 3:
            return []

        validation = DataValidator().validate_candlesticks(eligible)
        if not validation.is_valid:
            raise ValueError(f"invalid candle stream: {validation.error_type}")
        if any(
            current.available_at < previous.available_at
            for previous, current in zip(eligible, eligible[1:])
        ):
            raise ValueError("candle availability times must be chronological")

        gaps: List[FairValueGap] = []
        for index in range(len(eligible) - 2):
            first = eligible[index]
            third = eligible[index + 2]
            if third.low > first.high:
                gap = FairValueGap(
                    symbol=first.symbol,
                    timeframe=first.timeframe,
                    fvg_type=FVGType.BULLISH,
                    top_price=third.low,
                    bottom_price=first.high,
                    created_at=third.available_at,
                )
                gaps.append(
                    self._apply_mitigation(gap, eligible[index + 3 :])
                )
            elif third.high < first.low:
                gap = FairValueGap(
                    symbol=first.symbol,
                    timeframe=first.timeframe,
                    fvg_type=FVGType.BEARISH,
                    top_price=first.low,
                    bottom_price=third.high,
                    created_at=third.available_at,
                )
                gaps.append(
                    self._apply_mitigation(gap, eligible[index + 3 :])
                )
        return gaps

    @staticmethod
    def _apply_mitigation(
        gap: FairValueGap,
        later_candles: List[Candlestick],
    ) -> FairValueGap:
        current = gap
        for candle in later_candles:
            if gap.fvg_type is FVGType.BULLISH:
                fully_mitigated = candle.low <= gap.bottom_price
                touched = candle.low <= gap.top_price
            else:
                fully_mitigated = candle.high >= gap.top_price
                touched = candle.high >= gap.bottom_price

            if fully_mitigated:
                return replace(
                    current,
                    status=FVGStatus.FULLY_MITIGATED,
                    mitigated_at=candle.available_at,
                )
            if touched and current.status is FVGStatus.UNMITIGATED:
                current = replace(
                    current,
                    status=FVGStatus.PARTIALLY_MITIGATED,
                    mitigated_at=candle.available_at,
                )
        return current

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
