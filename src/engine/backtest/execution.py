"""Closed-candle limit-order fill simulation."""

from dataclasses import replace
from math import isfinite
from typing import Optional, Tuple

from core.domain import (
    Candlestick,
    Order,
    OrderStatus,
    OrderType,
    SignalSide,
)
from data.validation import DataValidator


class ExecutionEngine:
    """Apply explicit cost assumptions to unit-sized simulated orders."""

    def __init__(
        self,
        slippage_pct: float = 0.0,
        commission_rate: float = 0.0004,
    ) -> None:
        if not isfinite(slippage_pct) or not 0.0 <= slippage_pct < 1.0:
            raise ValueError("slippage_pct must be between 0.0 and 1.0")
        if not isfinite(commission_rate) or commission_rate < 0.0:
            raise ValueError("commission_rate must be finite and non-negative")
        self._slippage_pct = slippage_pct
        self._commission_rate = commission_rate

    @property
    def slippage_pct(self) -> float:
        return self._slippage_pct

    @property
    def commission_rate(self) -> float:
        return self._commission_rate

    def process_candle(
        self,
        order: Order,
        candle: Candlestick,
    ) -> Tuple[Order, Optional[str]]:
        if candle.symbol != order.symbol:
            raise ValueError("candle symbol must match order symbol")
        validation = DataValidator().validate_candlesticks([candle])
        if not validation.is_valid:
            raise ValueError(f"invalid candle: {validation.error_type}")
        if order.status is not OrderStatus.PENDING:
            return order, None
        if (
            order.created_at >= candle.available_at
            or candle.event_time < order.created_at
        ):
            return order, None
        if order.order_type is not OrderType.LIMIT:
            raise ValueError("unsupported order type")

        touched = (
            order.side is SignalSide.BUY and candle.low <= order.price
        ) or (
            order.side is SignalSide.SELL and candle.high >= order.price
        )
        if not touched:
            return order, None

        slippage_multiplier = (
            1.0 + self._slippage_pct
            if order.side is SignalSide.BUY
            else 1.0 - self._slippage_pct
        )
        fill_price = order.price * slippage_multiplier
        filled = replace(
            order,
            status=OrderStatus.FILLED,
            filled_at=candle.available_at,
            fill_price=fill_price,
            commission_paid=fill_price * self._commission_rate,
        )

        stop_touched = (
            order.side is SignalSide.BUY and candle.low <= order.stop_loss
        ) or (
            order.side is SignalSide.SELL and candle.high >= order.stop_loss
        )
        target_touched = (
            order.side is SignalSide.BUY and candle.high >= order.take_profit
        ) or (
            order.side is SignalSide.SELL and candle.low <= order.take_profit
        )
        if stop_touched:
            return filled, "ENTRY_BAR_STOP_AMBIGUITY"
        if target_touched:
            return filled, "TAKE_PROFIT"
        return filled, "ORDER_FILLED"
