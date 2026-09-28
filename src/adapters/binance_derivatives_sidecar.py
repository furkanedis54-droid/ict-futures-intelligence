"""Public Binance USD-M adapter with one shared weighted request budget."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
import json
import random
import time
from typing import Callable, Iterable
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from data.derivative_observations import (
    FundingSettlement,
    InstrumentSnapshot,
    OpenInterest5m,
    PerpetualKline5m,
    PremiumSnapshot,
    raw_sha256,
)


BASE_URL = "https://fapi.binance.com"


class VenueCircuitOpen(RuntimeError):
    """Raised when Binance explicitly requires the collector to stop polling."""


@dataclass(frozen=True, slots=True)
class PublicPayload:
    path: str
    query: str
    requested_at: datetime
    received_at: datetime
    content_type: str
    body: bytes
    server_date_at: datetime | None = None

    @property
    def sha256(self) -> str:
        return raw_sha256(self.body)

    def json(self) -> object:
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("venue response is not valid UTF-8 JSON") from exc


class WeightedRateBudget:
    """Thread-safe-by-construction sliding-window budget for a single caller."""

    def __init__(
        self,
        capacity: int,
        window_seconds: float,
        *,
        monotonic: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        if capacity <= 0 or window_seconds <= 0:
            raise ValueError("rate budget capacity and window must be positive")
        self.capacity = capacity
        self.window_seconds = window_seconds
        self._monotonic = monotonic
        self._sleep = sleeper
        self._events: deque[tuple[float, int]] = deque()
        self._used = 0
        self.wait_count = 0
        self.total_wait_seconds = 0.0

    def acquire(self, weight: int) -> float:
        if weight <= 0 or weight > self.capacity:
            raise ValueError("request weight must fit inside the rate budget")
        waited = 0.0
        while True:
            now = self._monotonic()
            while self._events and now - self._events[0][0] >= self.window_seconds:
                _, expired = self._events.popleft()
                self._used -= expired
            if self._used + weight <= self.capacity:
                self._events.append((now, weight))
                self._used += weight
                return waited
            wait = self.window_seconds - (now - self._events[0][0])
            delay = max(wait, 0.001)
            self.wait_count += 1
            self.total_wait_seconds += delay
            waited += delay
            self._sleep(delay)

    def telemetry_snapshot(self) -> dict[str, int | float]:
        return {
            "capacity": self.capacity,
            "window_seconds": self.window_seconds,
            "used_weight": self._used,
            "budget_wait_count": self.wait_count,
            "budget_wait_seconds": self.total_wait_seconds,
        }


class BinanceDerivativesPublicClient:
    def __init__(
        self,
        *,
        budget: WeightedRateBudget,
        timeout_seconds: float = 10.0,
        max_attempts: int = 4,
        opener: Callable[..., object] = urlopen,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        if timeout_seconds <= 0 or max_attempts <= 0:
            raise ValueError("timeout and max_attempts must be positive")
        self.budget = budget
        self.timeout_seconds = timeout_seconds
        self.max_attempts = max_attempts
        self._opener = opener
        self._sleep = sleeper
        self._attempt_count = 0
        self._success_count = 0
        self._http_418_count = 0
        self._http_429_count = 0
        self._other_http_error_count = 0
        self._network_retry_count = 0
        self._terminal_failure_count = 0
        self._last_success_at: datetime | None = None
        self._last_server_date_at: datetime | None = None
        self._last_clock_offset_seconds: float | None = None

    @staticmethod
    def _server_date(headers: object) -> datetime | None:
        getter = getattr(headers, "get", None)
        if getter is None:
            return None
        raw = getter("Date")
        if not raw:
            return None
        try:
            parsed = parsedate_to_datetime(str(raw))
            if parsed.tzinfo is None or parsed.utcoffset() is None:
                return None
            return parsed.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            return None

    def telemetry_snapshot(self, *, now: datetime | None = None) -> dict[str, object]:
        observed_at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        return {
            "attempt_count": self._attempt_count,
            "success_count": self._success_count,
            "http_418_count": self._http_418_count,
            "http_429_count": self._http_429_count,
            "other_http_error_count": self._other_http_error_count,
            "network_retry_count": self._network_retry_count,
            "terminal_failure_count": self._terminal_failure_count,
            "last_success_at": (
                self._last_success_at.isoformat() if self._last_success_at else None
            ),
            "last_server_date_at": (
                self._last_server_date_at.isoformat()
                if self._last_server_date_at else None
            ),
            "clock_offset_seconds": self._last_clock_offset_seconds,
            "clock_source": (
                "HTTP_DATE_HEADER_COARSE"
                if self._last_clock_offset_seconds is not None else None
            ),
            "observed_at": observed_at.isoformat(),
            "rate_budget": self.budget.telemetry_snapshot(),
        }

    def get(self, path: str, params: dict[str, object], *, weight: int) -> PublicPayload:
        query = urlencode(params)
        url = f"{BASE_URL}{path}" + (f"?{query}" if query else "")
        for attempt in range(self.max_attempts):
            self.budget.acquire(weight)
            self._attempt_count += 1
            requested_at = datetime.now(timezone.utc)
            request = Request(url, headers={"User-Agent": "ict-derivatives-sidecar/1.0"})
            try:
                with self._opener(request, timeout=self.timeout_seconds) as response:
                    body = response.read()
                    received_at = datetime.now(timezone.utc)
                    content_type = str(response.headers.get("Content-Type", ""))
                    server_date_at = self._server_date(response.headers)
                    payload = PublicPayload(
                        path=path,
                        query=query,
                        requested_at=requested_at,
                        received_at=received_at,
                        content_type=content_type,
                        body=body,
                        server_date_at=server_date_at,
                    )
                    parsed = payload.json()
                    if isinstance(parsed, dict) and int(parsed.get("code", 0)) < 0:
                        self._terminal_failure_count += 1
                        raise ValueError(f"venue error payload: {parsed.get('code')}")
                    self._success_count += 1
                    self._last_success_at = received_at
                    if server_date_at is not None:
                        midpoint = requested_at + (received_at - requested_at) / 2
                        self._last_server_date_at = server_date_at
                        self._last_clock_offset_seconds = (
                            server_date_at - midpoint
                        ).total_seconds()
                    return payload
            except HTTPError as exc:
                if exc.code == 418:
                    self._http_418_count += 1
                    self._terminal_failure_count += 1
                    raise VenueCircuitOpen("Binance IP ban response (HTTP 418)") from exc
                if exc.code == 429:
                    self._http_429_count += 1
                else:
                    self._other_http_error_count += 1
                if exc.code != 429 or attempt + 1 == self.max_attempts:
                    self._terminal_failure_count += 1
                    raise
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                delay = float(retry_after) if retry_after else min(60.0, 2.0 ** attempt)
                self._sleep(delay + random.uniform(0, 0.25))
            except (TimeoutError, OSError):
                if attempt + 1 == self.max_attempts:
                    self._terminal_failure_count += 1
                    raise
                self._network_retry_count += 1
                self._sleep(min(30.0, 2.0 ** attempt) + random.uniform(0, 0.25))
        raise AssertionError("unreachable request loop")

    def exchange_info(self) -> PublicPayload:
        return self.get("/fapi/v1/exchangeInfo", {}, weight=1)

    def closed_klines(
        self, symbol: str, *, event_at: datetime | None = None
    ) -> PublicPayload:
        params: dict[str, object] = {
            "symbol": symbol,
            "interval": "5m",
            "limit": 3,
        }
        if event_at is not None:
            event_ms = int(event_at.astimezone(timezone.utc).timestamp() * 1000)
            params = {
                "symbol": symbol,
                "interval": "5m",
                "startTime": event_ms,
                "endTime": event_ms + 5 * 60 * 1000 - 1,
                "limit": 1,
            }
        return self.get(
            "/fapi/v1/klines",
            params,
            weight=1,
        )

    def open_interest_history(self, symbol: str, *, event_at: datetime) -> PublicPayload:
        event_ms = int(event_at.astimezone(timezone.utc).timestamp() * 1000)
        return self.get(
            "/futures/data/openInterestHist",
            {
                "symbol": symbol,
                "period": "5m",
                "startTime": event_ms,
                "endTime": event_ms,
                "limit": 1,
            },
            weight=1,
        )

    def premium_index(self) -> PublicPayload:
        return self.get("/fapi/v1/premiumIndex", {}, weight=10)

    def funding_history(self, symbol: str) -> PublicPayload:
        return self.get("/fapi/v1/fundingRate", {"symbol": symbol, "limit": 3}, weight=1)


def _dt(milliseconds: object) -> datetime:
    return datetime.fromtimestamp(int(milliseconds) / 1000, tz=timezone.utc)


def _decimal(value: object, field: str) -> Decimal:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid decimal field: {field}") from exc


def parse_latest_closed_kline(
    symbol: str, payload: PublicPayload, *, now: datetime
) -> PerpetualKline5m:
    rows = payload.json()
    if not isinstance(rows, list):
        raise ValueError("kline response must be a list")
    closed = [row for row in rows if _dt(row[6]) + timedelta(milliseconds=1) <= now]
    if not closed:
        raise ValueError("no closed 5m kline in response")
    row = max(closed, key=lambda item: int(item[0]))
    available_at = _dt(row[6]) + timedelta(milliseconds=1)
    return PerpetualKline5m(
        symbol=symbol,
        event_at=_dt(row[0]),
        received_at=payload.received_at,
        available_at=available_at,
        raw_sha256=payload.sha256,
        open=_decimal(row[1], "open"),
        high=_decimal(row[2], "high"),
        low=_decimal(row[3], "low"),
        close=_decimal(row[4], "close"),
        base_volume=_decimal(row[5], "base_volume"),
        quote_volume=_decimal(row[7], "quote_volume"),
        trade_count=int(row[8]),
        taker_buy_base=_decimal(row[9], "taker_buy_base"),
        taker_buy_quote=_decimal(row[10], "taker_buy_quote"),
    )


def parse_latest_open_interest(
    symbol: str,
    payload: PublicPayload,
    *,
    expected_event_at: datetime | None = None,
) -> OpenInterest5m:
    rows = payload.json()
    if not isinstance(rows, list) or not rows:
        raise ValueError("open-interest response must be a non-empty list")
    if expected_event_at is not None:
        expected_ms = int(expected_event_at.astimezone(timezone.utc).timestamp() * 1000)
        matching = [row for row in rows if int(row["timestamp"]) == expected_ms]
        if len(matching) != 1:
            raise ValueError("exact open-interest boundary was not returned")
        row = matching[0]
    else:
        row = max(rows, key=lambda item: int(item["timestamp"]))
    event_at = _dt(row["timestamp"])
    return OpenInterest5m(
        symbol=symbol,
        event_at=event_at,
        received_at=payload.received_at,
        available_at=payload.received_at,
        raw_sha256=payload.sha256,
        contracts=_decimal(row["sumOpenInterest"], "sumOpenInterest"),
        quote_value=_decimal(row["sumOpenInterestValue"], "sumOpenInterestValue"),
    )


def parse_premium_snapshots(
    payload: PublicPayload, symbols: set[str]
) -> list[PremiumSnapshot]:
    rows = payload.json()
    if not isinstance(rows, list):
        raise ValueError("premium-index response must be a list")
    results: list[PremiumSnapshot] = []
    for row in rows:
        symbol = str(row.get("symbol", ""))
        if symbol not in symbols:
            continue
        mark = _decimal(row["markPrice"], "markPrice")
        index = _decimal(row["indexPrice"], "indexPrice")
        results.append(PremiumSnapshot(
            symbol=symbol,
            event_at=_dt(row["time"]),
            received_at=payload.received_at,
            available_at=payload.received_at,
            raw_sha256=payload.sha256,
            mark_price=mark,
            index_price=index,
            basis=mark - index,
            indicative_funding_rate=_decimal(row["lastFundingRate"], "lastFundingRate"),
            interest_rate=_decimal(row["interestRate"], "interestRate"),
            next_funding_at=_dt(row["nextFundingTime"]),
        ))
    return results


def parse_funding_settlements(symbol: str, payload: PublicPayload) -> list[FundingSettlement]:
    rows = payload.json()
    if not isinstance(rows, list):
        raise ValueError("funding response must be a list")
    results: list[FundingSettlement] = []
    for row in rows:
        mark_value = row.get("markPrice")
        results.append(FundingSettlement(
            symbol=symbol,
            event_at=_dt(row["fundingTime"]),
            received_at=payload.received_at,
            available_at=payload.received_at,
            raw_sha256=payload.sha256,
            funding_rate=_decimal(row["fundingRate"], "fundingRate"),
            mark_price=(
                _decimal(mark_value, "markPrice") if mark_value not in (None, "") else None
            ),
        ))
    return results


def parse_instrument_snapshots(
    payload: PublicPayload, cohort: Iterable[str], *, snapshot_at: datetime
) -> list[InstrumentSnapshot]:
    document = payload.json()
    if not isinstance(document, dict):
        raise ValueError("exchange-info response must be an object")
    by_symbol = {str(row.get("symbol", "")): row for row in document.get("symbols", [])}
    results: list[InstrumentSnapshot] = []
    for symbol in cohort:
        row = by_symbol.get(symbol)
        filters = {item.get("filterType"): item for item in (row or {}).get("filters", [])}
        price_filter = filters.get("PRICE_FILTER", {})
        lot_filter = filters.get("LOT_SIZE", {})
        notional_filter = filters.get("MIN_NOTIONAL", {})
        eligible = bool(
            row
            and row.get("status") == "TRADING"
            and row.get("contractType") == "PERPETUAL"
            and row.get("quoteAsset") == "USDT"
        )
        results.append(InstrumentSnapshot(
            symbol=symbol,
            snapshot_at=snapshot_at,
            received_at=payload.received_at,
            available_at=payload.received_at,
            status=str((row or {}).get("status", "NOT_LISTED")),
            eligible=eligible,
            onboard_at=_dt(row["onboardDate"]) if row and row.get("onboardDate") else None,
            delivery_at=_dt(row["deliveryDate"]) if row and row.get("deliveryDate") else None,
            tick_size=(
                _decimal(price_filter["tickSize"], "tickSize")
                if price_filter.get("tickSize") is not None else None
            ),
            quantity_step=(
                _decimal(lot_filter["stepSize"], "stepSize")
                if lot_filter.get("stepSize") is not None else None
            ),
            minimum_notional=(
                _decimal(notional_filter["notional"], "notional")
                if notional_filter.get("notional") is not None else None
            ),
            raw_sha256=payload.sha256,
        ))
    return results
