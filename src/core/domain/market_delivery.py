"""Immutable assessment of a fresh quote for a confirmed market entry."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum
from math import isfinite

from .opportunity import OpportunityStage


@dataclass(frozen=True, slots=True)
class L1ExecutionSnapshot:
    """Point-in-time Binance USD-M top-of-book and derivatives context."""

    symbol: str
    venue: str
    captured_at: datetime
    book_event_at: datetime
    mark_event_at: datetime
    bid_price: float
    bid_quantity: float
    ask_price: float
    ask_quantity: float
    mark_price: float
    index_price: float
    funding_rate: float
    next_funding_at: datetime
    schema_version: int = 1

    def __post_init__(self) -> None:
        if not self.symbol or not self.venue:
            raise ValueError("L1 snapshot identity must not be empty")
        for name in (
            "captured_at", "book_event_at", "mark_event_at", "next_funding_at"
        ):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() != timedelta(0):
                raise ValueError(f"{name} must use UTC")
        prices = (
            self.bid_price, self.ask_price, self.mark_price, self.index_price
        )
        if any(not isfinite(value) or value <= 0 for value in prices):
            raise ValueError("L1 prices must be finite and positive")
        if self.ask_price < self.bid_price:
            raise ValueError("L1 ask cannot be below bid")
        if any(
            not isfinite(value) or value < 0
            for value in (self.bid_quantity, self.ask_quantity)
        ):
            raise ValueError("L1 quantities must be finite and non-negative")
        if not isfinite(self.funding_rate):
            raise ValueError("funding_rate must be finite")
        if self.schema_version != 1:
            raise ValueError("unsupported L1 snapshot schema version")

    @property
    def mid_price(self) -> float:
        return (self.bid_price + self.ask_price) / 2.0

    @property
    def spread(self) -> float:
        return self.ask_price - self.bid_price

    @property
    def spread_bps(self) -> float:
        return self.spread / self.mid_price * 10_000.0


class MarketDeliveryReason(str, Enum):
    MARKET_ENTRY_ACTIONABLE = "MARKET_ENTRY_ACTIONABLE"
    ADVERSE_ENTRY_DRIFT_EXCEEDED = "ADVERSE_ENTRY_DRIFT_EXCEEDED"
    LIVE_RR_BELOW_MINIMUM = "LIVE_RR_BELOW_MINIMUM"
    STRUCTURAL_STOP_PASSED = "STRUCTURAL_STOP_PASSED"
    TARGET_ALREADY_PASSED = "TARGET_ALREADY_PASSED"
    CONFIRMATION_QUOTE_EXPIRED = "CONFIRMATION_QUOTE_EXPIRED"


@dataclass(frozen=True, slots=True)
class MarketDeliveryAssessment:
    base_signal_id: str
    confirmation_signal_id: str
    stage: OpportunityStage
    reason_code: MarketDeliveryReason
    confirmation_at: datetime
    evaluated_at: datetime
    modeled_entry: float
    current_price: float
    adverse_entry_drift_r: float
    live_rr: float
    confirmation_age_ms: float
    quote_latency_ms: float
    policy_version: str

    def __post_init__(self) -> None:
        if not self.base_signal_id or not self.confirmation_signal_id:
            raise ValueError("market delivery signal identities must not be empty")
        if not self.policy_version:
            raise ValueError("policy_version must not be empty")
        for name in ("confirmation_at", "evaluated_at"):
            value = getattr(self, name)
            if value.tzinfo is None or value.utcoffset() != timedelta(0):
                raise ValueError(f"{name} must use UTC")
        if self.evaluated_at < self.confirmation_at:
            raise ValueError("evaluated_at cannot precede confirmation")
        for name in (
            "modeled_entry",
            "current_price",
            "adverse_entry_drift_r",
            "live_rr",
            "confirmation_age_ms",
            "quote_latency_ms",
        ):
            value = getattr(self, name)
            if not isfinite(value):
                raise ValueError(f"{name} must be finite")
        if self.modeled_entry <= 0 or self.current_price <= 0:
            raise ValueError("market delivery prices must be positive")
        if self.confirmation_age_ms < 0 or self.quote_latency_ms < 0:
            raise ValueError("market delivery latencies must not be negative")
