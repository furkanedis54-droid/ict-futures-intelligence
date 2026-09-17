"""Causal Order Block detection and immutable lifecycle projection."""

from dataclasses import replace
from datetime import datetime, timedelta
from typing import List, Optional

from core.domain import (
    Candlestick,
    MarketTrend,
    OBStatus,
    OBType,
    OrderBlock,
    StructureBreak,
)
from data.validation import DataValidator


class OrderBlockDetector:
    """Derive OBs exclusively from confirmed BOS/MSS events."""

    def detect_order_blocks(
        self,
        candles: List[Candlestick],
        breaks: List[StructureBreak],
        as_of: Optional[datetime] = None,
    ) -> List[OrderBlock]:
        if as_of is not None:
            self._require_utc(as_of, "as_of")
        eligible_candles = [
            candle
            for candle in candles
            if as_of is None or candle.available_at <= as_of
        ]
        eligible_breaks = [
            item
            for item in breaks
            if as_of is None or item.confirmed_at <= as_of
        ]
        if not eligible_candles or not eligible_breaks:
            return []

        validation = DataValidator().validate_candlesticks(eligible_candles)
        if not validation.is_valid:
            raise ValueError(f"invalid candle stream: {validation.error_type}")
        if any(
            current.available_at < previous.available_at
            for previous, current in zip(
                eligible_candles, eligible_candles[1:]
            )
        ):
            raise ValueError("candle availability times must be chronological")
        if len(set(eligible_breaks)) != len(eligible_breaks):
            raise ValueError("breaks must not contain duplicates")

        symbol = eligible_candles[0].symbol
        timeframe = eligible_candles[0].timeframe
        if any(
            item.symbol != symbol or item.timeframe != timeframe
            for item in eligible_breaks
        ):
            raise ValueError("breaks must match the candle stream")

        candle_indexes = {
            candle: index for index, candle in enumerate(eligible_candles)
        }
        order_blocks: List[OrderBlock] = []
        for item in sorted(
            eligible_breaks,
            key=lambda event: (event.confirmed_at, event.event_time),
        ):
            break_index = candle_indexes.get(item.breaking_candle)
            if break_index is None:
                raise ValueError("breaking candle must exist in candle stream")
            source = self._find_opposing_candle(
                eligible_candles[:break_index], item.direction
            )
            if source is None:
                continue
            ob_type = (
                OBType.BULLISH
                if item.direction is MarketTrend.BULLISH
                else OBType.BEARISH
            )
            order_block = OrderBlock(
                symbol=symbol,
                timeframe=timeframe,
                ob_type=ob_type,
                high_price=source.high,
                low_price=source.low,
                candle=source,
                triggering_break=item,
                created_at=item.confirmed_at,
            )
            order_blocks.append(
                self._apply_lifecycle(
                    order_block, eligible_candles[break_index + 1 :]
                )
            )
        return order_blocks

    @staticmethod
    def _find_opposing_candle(
        preceding: List[Candlestick], direction: MarketTrend
    ) -> Candlestick | None:
        for candle in reversed(preceding):
            if direction is MarketTrend.BULLISH and candle.close < candle.open:
                return candle
            if direction is MarketTrend.BEARISH and candle.close > candle.open:
                return candle
        return None

    @staticmethod
    def _apply_lifecycle(
        order_block: OrderBlock,
        later_candles: List[Candlestick],
    ) -> OrderBlock:
        for candle in later_candles:
            if candle.available_at <= order_block.created_at:
                continue
            if order_block.ob_type is OBType.BULLISH:
                if candle.close < order_block.low_price:
                    return replace(
                        order_block,
                        status=OBStatus.INVALIDATED,
                        resolved_at=candle.available_at,
                    )
            elif candle.close > order_block.high_price:
                return replace(
                    order_block,
                    status=OBStatus.INVALIDATED,
                    resolved_at=candle.available_at,
                )

            overlaps_zone = (
                candle.low <= order_block.high_price
                and candle.high >= order_block.low_price
            )
            if overlaps_zone:
                return replace(
                    order_block,
                    status=OBStatus.MITIGATED,
                    resolved_at=candle.available_at,
                )
        return order_block

    @staticmethod
    def _require_utc(value: datetime, field_name: str) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{field_name} must be timezone-aware")
        if value.utcoffset() != timedelta(0):
            raise ValueError(f"{field_name} must use UTC")
