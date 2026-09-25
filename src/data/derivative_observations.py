"""Typed, observation-only contracts for the derivatives data sidecar."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
import hashlib


VENUE = "BINANCE_USDM"
TIMEFRAME = "5m"


class DerivativeFamily(StrEnum):
    KLINE_5M = "KLINE_5M"
    OPEN_INTEREST_5M = "OPEN_INTEREST_5M"
    PREMIUM_SNAPSHOT = "PREMIUM_SNAPSHOT"
    FUNDING_SETTLEMENT = "FUNDING_SETTLEMENT"
    INSTRUMENT_SNAPSHOT = "INSTRUMENT_SNAPSHOT"


def utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def positive(value: Decimal, name: str, *, allow_zero: bool = False) -> None:
    if not value.is_finite() or value < 0 or (value == 0 and not allow_zero):
        qualifier = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{name} must be finite and {qualifier}")


def raw_sha256(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


@dataclass(frozen=True, slots=True)
class ObservationEnvelope:
    symbol: str
    event_at: datetime
    received_at: datetime
    available_at: datetime
    raw_sha256: str
    quality: str = "LIVE"

    def __post_init__(self) -> None:
        if not self.symbol or self.symbol != self.symbol.upper():
            raise ValueError("symbol must be non-empty uppercase")
        event_at = utc(self.event_at, "event_at")
        received_at = utc(self.received_at, "received_at")
        available_at = utc(self.available_at, "available_at")
        if available_at < event_at:
            raise ValueError("available_at must not precede event_at")
        if received_at < event_at:
            raise ValueError("received_at must not precede event_at")
        if len(self.raw_sha256) != 64:
            raise ValueError("raw_sha256 must be a SHA-256 hex digest")
        if self.quality not in {"LIVE", "RECOVERED"}:
            raise ValueError("quality must be LIVE or RECOVERED")
        object.__setattr__(self, "event_at", event_at)
        object.__setattr__(self, "received_at", received_at)
        object.__setattr__(self, "available_at", available_at)


@dataclass(frozen=True, slots=True)
class PerpetualKline5m(ObservationEnvelope):
    open: Decimal = Decimal(0)
    high: Decimal = Decimal(0)
    low: Decimal = Decimal(0)
    close: Decimal = Decimal(0)
    base_volume: Decimal = Decimal(0)
    quote_volume: Decimal = Decimal(0)
    trade_count: int = 0
    taker_buy_base: Decimal = Decimal(0)
    taker_buy_quote: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        super(PerpetualKline5m, self).__post_init__()
        for name in ("open", "high", "low", "close"):
            positive(getattr(self, name), name)
        for name in ("base_volume", "quote_volume", "taker_buy_base", "taker_buy_quote"):
            positive(getattr(self, name), name, allow_zero=True)
        if self.low > min(self.open, self.close) or self.high < max(self.open, self.close):
            raise ValueError("OHLC ordering is invalid")
        if self.low > self.high or self.trade_count < 0:
            raise ValueError("kline range or trade count is invalid")


@dataclass(frozen=True, slots=True)
class OpenInterest5m(ObservationEnvelope):
    contracts: Decimal = Decimal(0)
    quote_value: Decimal = Decimal(0)

    def __post_init__(self) -> None:
        super(OpenInterest5m, self).__post_init__()
        positive(self.contracts, "contracts", allow_zero=True)
        positive(self.quote_value, "quote_value", allow_zero=True)


@dataclass(frozen=True, slots=True)
class PremiumSnapshot(ObservationEnvelope):
    mark_price: Decimal = Decimal(0)
    index_price: Decimal = Decimal(0)
    basis: Decimal = Decimal(0)
    indicative_funding_rate: Decimal = Decimal(0)
    interest_rate: Decimal = Decimal(0)
    next_funding_at: datetime = datetime(1970, 1, 1, tzinfo=timezone.utc)

    def __post_init__(self) -> None:
        super(PremiumSnapshot, self).__post_init__()
        positive(self.mark_price, "mark_price")
        positive(self.index_price, "index_price")
        for name in ("basis", "indicative_funding_rate", "interest_rate"):
            if not getattr(self, name).is_finite():
                raise ValueError(f"{name} must be finite")
        object.__setattr__(self, "next_funding_at", utc(self.next_funding_at, "next_funding_at"))


@dataclass(frozen=True, slots=True)
class FundingSettlement(ObservationEnvelope):
    funding_rate: Decimal = Decimal(0)
    mark_price: Decimal | None = None

    def __post_init__(self) -> None:
        super(FundingSettlement, self).__post_init__()
        if not self.funding_rate.is_finite():
            raise ValueError("funding_rate must be finite")
        if self.mark_price is not None:
            positive(self.mark_price, "mark_price")


@dataclass(frozen=True, slots=True)
class InstrumentSnapshot:
    symbol: str
    snapshot_at: datetime
    received_at: datetime
    available_at: datetime
    status: str
    eligible: bool
    onboard_at: datetime | None
    delivery_at: datetime | None
    tick_size: Decimal | None
    quantity_step: Decimal | None
    minimum_notional: Decimal | None
    raw_sha256: str

    def __post_init__(self) -> None:
        if not self.symbol or self.symbol != self.symbol.upper():
            raise ValueError("symbol must be non-empty uppercase")
        for name in ("snapshot_at", "received_at", "available_at"):
            object.__setattr__(self, name, utc(getattr(self, name), name))
        if self.onboard_at is not None:
            object.__setattr__(self, "onboard_at", utc(self.onboard_at, "onboard_at"))
        if self.delivery_at is not None:
            object.__setattr__(self, "delivery_at", utc(self.delivery_at, "delivery_at"))
        for name in ("tick_size", "quantity_step", "minimum_notional"):
            value = getattr(self, name)
            if value is not None:
                positive(value, name, allow_zero=name == "minimum_notional")
        if len(self.raw_sha256) != 64:
            raise ValueError("raw_sha256 must be a SHA-256 hex digest")
