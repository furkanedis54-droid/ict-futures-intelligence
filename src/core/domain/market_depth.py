"""Immutable visible-depth contracts and deterministic book-walk estimates."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from math import isfinite

from .signal import SignalSide


@dataclass(frozen=True, slots=True)
class DepthLevel:
    price: float
    quantity: float

    def __post_init__(self) -> None:
        if not isfinite(self.price) or self.price <= 0:
            raise ValueError("depth price must be finite and positive")
        if not isfinite(self.quantity) or self.quantity <= 0:
            raise ValueError("depth quantity must be finite and positive")


@dataclass(frozen=True, slots=True)
class BookWalkEstimate:
    side: SignalSide
    requested_quote_notional: float
    target_base_quantity: float
    filled_base_quantity: float
    fill_fraction: float
    average_price: float
    worst_price: float
    top_price: float
    slippage_bps: float
    size_to_top_ratio: float
    consumed_levels: int
    visible_quote_notional: float

    def __post_init__(self) -> None:
        numeric = (
            self.requested_quote_notional, self.target_base_quantity,
            self.filled_base_quantity, self.fill_fraction, self.average_price,
            self.worst_price, self.top_price, self.slippage_bps,
            self.size_to_top_ratio, self.visible_quote_notional,
        )
        if any(not isfinite(value) for value in numeric):
            raise ValueError("book-walk values must be finite")
        if self.requested_quote_notional <= 0 or self.target_base_quantity <= 0:
            raise ValueError("requested book-walk size must be positive")
        if not 0 < self.fill_fraction <= 1:
            raise ValueError("fill_fraction must be in (0, 1]")
        if self.consumed_levels <= 0:
            raise ValueError("book walk must consume at least one level")
        if self.slippage_bps < 0 or self.size_to_top_ratio <= 0:
            raise ValueError("book-walk impact values must be non-negative")


@dataclass(frozen=True, slots=True)
class DepthExecutionSnapshot:
    symbol: str
    venue: str
    captured_at: datetime
    event_at: datetime
    transaction_at: datetime
    last_update_id: int
    bids: tuple[DepthLevel, ...]
    asks: tuple[DepthLevel, ...]
    requested_limit: int
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not self.symbol or not self.venue:
            raise ValueError("depth snapshot identity must not be empty")
        for name in ("captured_at", "event_at", "transaction_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() != timedelta(0):
                raise ValueError(f"{name} must use UTC")
        if self.last_update_id < 0:
            raise ValueError("last_update_id must be non-negative")
        if self.requested_limit not in {5, 10, 20}:
            raise ValueError("depth limit must be 5, 10, or 20")
        if not self.bids or not self.asks:
            raise ValueError("both depth sides must contain levels")
        if len(self.bids) > self.requested_limit or len(self.asks) > self.requested_limit:
            raise ValueError("depth response exceeds requested limit")
        if any(a.price <= b.price for a, b in zip(self.bids, self.bids[1:])):
            raise ValueError("bids must be strictly descending")
        if any(a.price >= b.price for a, b in zip(self.asks, self.asks[1:])):
            raise ValueError("asks must be strictly ascending")
        if self.asks[0].price < self.bids[0].price:
            raise ValueError("depth book cannot be crossed")
        if self.schema_version != 1:
            raise ValueError("unsupported depth schema version")

    def estimate(self, side: SignalSide, quote_notional: float) -> BookWalkEstimate:
        if not isfinite(quote_notional) or quote_notional <= 0:
            raise ValueError("quote_notional must be finite and positive")
        levels = self.asks if side is SignalSide.BUY else self.bids
        target_base = quote_notional / levels[0].price
        return self._walk(side, quote_notional, target_base)

    def estimate_base_quantity(
        self,
        side: SignalSide,
        base_quantity: float,
        *,
        reference_quote_notional: float,
    ) -> BookWalkEstimate:
        if not isfinite(base_quantity) or base_quantity <= 0:
            raise ValueError("base_quantity must be finite and positive")
        if not isfinite(reference_quote_notional) or reference_quote_notional <= 0:
            raise ValueError("reference quote notional must be finite and positive")
        return self._walk(side, reference_quote_notional, base_quantity)

    def _walk(
        self, side: SignalSide, quote_notional: float, target_base: float
    ) -> BookWalkEstimate:
        levels = self.asks if side is SignalSide.BUY else self.bids
        top = levels[0]
        remaining = target_base
        filled = 0.0
        quote_value = 0.0
        consumed = 0
        worst = top.price
        for level in levels:
            take = min(remaining, level.quantity)
            if take <= 0:
                continue
            filled += take
            quote_value += take * level.price
            remaining -= take
            consumed += 1
            worst = level.price
            if remaining <= 1e-15:
                break
        if filled <= 0:
            raise ValueError("visible depth contains no executable quantity")
        average = quote_value / filled
        slippage = (
            (average / top.price - 1.0) * 10_000.0
            if side is SignalSide.BUY
            else (1.0 - average / top.price) * 10_000.0
        )
        visible_quote = sum(level.price * level.quantity for level in levels)
        return BookWalkEstimate(
            side=side,
            requested_quote_notional=float(quote_notional),
            target_base_quantity=target_base,
            filled_base_quantity=filled,
            fill_fraction=min(1.0, filled / target_base),
            average_price=average,
            worst_price=worst,
            top_price=top.price,
            slippage_bps=max(0.0, slippage),
            size_to_top_ratio=target_base / top.quantity,
            consumed_levels=consumed,
            visible_quote_notional=visible_quote,
        )
