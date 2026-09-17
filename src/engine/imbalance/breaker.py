"""Causal Breaker Block conversion and lifecycle projection."""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import List, Optional

from core.domain import (
    BreakerBlock,
    BreakerStatus,
    BreakerType,
    Candlestick,
    MarketTrend,
    OBStatus,
    OBType,
    OrderBlock,
    StructureBreak,
)
from data.validation import DataValidator


class BreakerBlockDetector:
    """Convert only OBs invalidated by a matching opposing break."""

    def detect_breaker_blocks(
        self,
        order_blocks: List[OrderBlock],
        breaks: List[StructureBreak],
        candles: List[Candlestick],
        as_of: Optional[datetime] = None,
    ) -> List[BreakerBlock]:
        if as_of is not None:
            self._require_utc(as_of, "as_of")

        eligible_candles = [
            candle for candle in candles
            if as_of is None or candle.available_at <= as_of
        ]
        eligible_breaks = [
            item for item in breaks
            if as_of is None or item.confirmed_at <= as_of
        ]
        eligible_obs = [
            item for item in order_blocks
            if item.created_at <= (as_of or item.created_at)
        ]
        if not eligible_candles or not eligible_breaks or not eligible_obs:
            return []

        validation = DataValidator().validate_candlesticks(eligible_candles)
        if not validation.is_valid:
            raise ValueError(f"invalid candle stream: {validation.error_type}")
        if any(
            current.available_at < previous.available_at
            for previous, current in zip(eligible_candles, eligible_candles[1:])
        ):
            raise ValueError("candle availability times must be chronological")
        if len(set(eligible_breaks)) != len(eligible_breaks):
            raise ValueError("breaks must not contain duplicates")
        if len(set(eligible_obs)) != len(eligible_obs):
            raise ValueError("order_blocks must not contain duplicates")

        symbol = eligible_candles[0].symbol
        timeframe = eligible_candles[0].timeframe
        if any(
            item.symbol != symbol or item.timeframe != timeframe
            for item in [*eligible_breaks, *eligible_obs]
        ):
            raise ValueError("inputs must match the candle stream")

        candle_indexes = {
            candle: index for index, candle in enumerate(eligible_candles)
        }
        ordered_breaks = sorted(
            eligible_breaks,
            key=lambda event: (event.confirmed_at, event.event_time),
        )
        breakers: List[BreakerBlock] = []
        for order_block in sorted(
            eligible_obs, key=lambda item: (item.created_at, item.candle.event_time)
        ):
            if order_block.status is not OBStatus.INVALIDATED:
                continue
            invalidating_break = self._find_invalidating_break(
                order_block, ordered_breaks
            )
            if invalidating_break is None:
                continue
            break_index = candle_indexes.get(invalidating_break.breaking_candle)
            if break_index is None:
                raise ValueError("breaking candle must exist in candle stream")
            breaker_type = (
                BreakerType.BULLISH
                if invalidating_break.direction is MarketTrend.BULLISH
                else BreakerType.BEARISH
            )
            breaker = BreakerBlock(
                symbol=order_block.symbol,
                timeframe=order_block.timeframe,
                breaker_type=breaker_type,
                high_price=order_block.high_price,
                low_price=order_block.low_price,
                original_ob=order_block,
                invalidating_break=invalidating_break,
                created_at=invalidating_break.confirmed_at,
            )
            breakers.append(
                self._apply_lifecycle(breaker, eligible_candles[break_index + 1 :])
            )
        return breakers

    @staticmethod
    def _find_invalidating_break(
        order_block: OrderBlock,
        breaks: List[StructureBreak],
    ) -> StructureBreak | None:
        for item in breaks:
            if item.confirmed_at != order_block.resolved_at:
                continue
            if order_block.ob_type is OBType.BEARISH:
                if (
                    item.direction is MarketTrend.BULLISH
                    and item.breaking_candle.close > order_block.high_price
                ):
                    return item
            elif (
                item.direction is MarketTrend.BEARISH
                and item.breaking_candle.close < order_block.low_price
            ):
                return item
        return None

    @staticmethod
    def _apply_lifecycle(
        breaker: BreakerBlock,
        later_candles: List[Candlestick],
    ) -> BreakerBlock:
        for candle in later_candles:
            if candle.available_at <= breaker.created_at:
                continue
            if (
                candle.low <= breaker.high_price
                and candle.high >= breaker.low_price
            ):
                return replace(
                    breaker,
                    status=BreakerStatus.MITIGATED,
                    resolved_at=candle.available_at,
                )
        return breaker

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
