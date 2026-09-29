"""Small Binance USD-M Futures REST adapter.

Only public market-data endpoints live here.  Keeping REST conversion in one
place ensures the warm-up path and the WebSocket path produce the same domain
contract without involving strategy code.
"""
from __future__ import annotations

import json
import random
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta, timezone
from pathlib import Path
import time
from typing import Callable
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from core.domain import (
    Candlestick,
    DepthExecutionSnapshot,
    DepthLevel,
    L1ExecutionSnapshot,
)
from adapters.public_request_telemetry import PublicRequestTelemetryRecorder
from adapters.public_request_resilience import (
    PublicRequestCircuitBreaker,
    PublicRequestCircuitOpen,
    PublicRequestPolicy,
    PublicRequestResilienceConfig,
    WeightedRequestBudget,
    load_public_request_resilience_config,
    usdm_kline_request_weight,
)


_INTERVALS = {"15m", "1h", "4h", "1d"}
_INTERVAL_DURATIONS = {
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "4h": timedelta(hours=4),
    "1d": timedelta(days=1),
}
_REQUEST_TELEMETRY = PublicRequestTelemetryRecorder(None)
_REQUEST_POLICY: PublicRequestPolicy | None = None
_REQUEST_BUDGET: WeightedRequestBudget | None = None
_REQUEST_CIRCUIT: PublicRequestCircuitBreaker | None = None
_REQUEST_SLEEP: Callable[[float], None] = time.sleep
_REQUEST_JITTER: Callable[[], float] = random.random


def configure_public_request_telemetry(
    path: Path | None,
    resilience_config_path: Path | None = None,
    *,
    sleeper: Callable[[float], None] = time.sleep,
    jitter: Callable[[], float] = random.random,
    monotonic: Callable[[], float] = time.monotonic,
    maximum_request_weight_capacity: int | None = None,
) -> PublicRequestResilienceConfig | None:
    """Configure one public-data request boundary at collector startup."""
    global _REQUEST_TELEMETRY, _REQUEST_POLICY, _REQUEST_BUDGET
    global _REQUEST_CIRCUIT, _REQUEST_SLEEP, _REQUEST_JITTER
    _REQUEST_SLEEP = sleeper
    _REQUEST_JITTER = jitter
    if resilience_config_path is None:
        _REQUEST_POLICY = None
        _REQUEST_BUDGET = None
        _REQUEST_CIRCUIT = None
        _REQUEST_TELEMETRY = PublicRequestTelemetryRecorder(path)
        return None
    config = load_public_request_resilience_config(resilience_config_path)
    capacity = config.request_weight_capacity
    if maximum_request_weight_capacity is not None:
        if not 0 < maximum_request_weight_capacity <= capacity:
            raise ValueError("request weight override must be positive and no larger than policy")
        capacity = maximum_request_weight_capacity
    _REQUEST_POLICY = config.retry_policy
    _REQUEST_BUDGET = WeightedRequestBudget(
        capacity,
        config.request_weight_window_seconds,
        monotonic=monotonic,
        sleeper=sleeper,
    )
    _REQUEST_CIRCUIT = PublicRequestCircuitBreaker(monotonic=monotonic)
    _REQUEST_TELEMETRY = PublicRequestTelemetryRecorder(
        path,
        retry_policy=config.policy_version,
        rate_budget=_REQUEST_BUDGET.snapshot(),
        changes_request_behavior=True,
    )
    return config


def public_request_telemetry_snapshot() -> dict:
    return _REQUEST_TELEMETRY.snapshot()


def fetch_current_price(symbol: str, *, timeout: float = 5.0) -> float:
    """Return the latest Binance USD-M Futures transaction price."""
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("symbol must not be empty")
    query = urlencode({"symbol": symbol})
    payload = _read_json(
        f"https://fapi.binance.com/fapi/v1/ticker/price?{query}",
        timeout=timeout,
        weight=1,
    )
    try:
        price = float(payload["price"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("invalid current-price response") from exc
    if price <= 0:
        raise ValueError("current price must be positive")
    return price


def fetch_l1_execution_snapshot(
    symbol: str, *, timeout: float = 5.0
) -> L1ExecutionSnapshot:
    """Capture public top-of-book, mark/index and funding facts.

    The two REST responses are retained with their exchange timestamps. This
    is observation-only telemetry and is not an order acknowledgement.
    """
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("symbol must not be empty")
    query = urlencode({"symbol": symbol})
    book = _read_json(
        f"https://fapi.binance.com/fapi/v1/ticker/bookTicker?{query}",
        timeout=timeout,
        weight=2,
    )
    premium = _read_json(
        f"https://fapi.binance.com/fapi/v1/premiumIndex?{query}",
        timeout=timeout,
        weight=1,
    )
    try:
        if book["symbol"] != symbol or premium["symbol"] != symbol:
            raise ValueError("symbol mismatch")
        return L1ExecutionSnapshot(
            symbol=symbol,
            venue="BINANCE_USDM",
            captured_at=datetime.now(timezone.utc),
            book_event_at=datetime.fromtimestamp(
                int(book["time"]) / 1000, tz=timezone.utc
            ),
            mark_event_at=datetime.fromtimestamp(
                int(premium["time"]) / 1000, tz=timezone.utc
            ),
            bid_price=float(book["bidPrice"]),
            bid_quantity=float(book["bidQty"]),
            ask_price=float(book["askPrice"]),
            ask_quantity=float(book["askQty"]),
            mark_price=float(premium["markPrice"]),
            index_price=float(premium["indexPrice"]),
            funding_rate=float(premium["lastFundingRate"]),
            next_funding_at=datetime.fromtimestamp(
                int(premium["nextFundingTime"]) / 1000, tz=timezone.utc
            ),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("invalid L1 execution snapshot response") from exc


def fetch_depth_execution_snapshot(
    symbol: str, *, limit: int = 20, timeout: float = 5.0
) -> DepthExecutionSnapshot:
    """Capture a bounded Binance USD-M visible order-book snapshot."""
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("symbol must not be empty")
    if limit not in {5, 10, 20}:
        raise ValueError("depth limit must be 5, 10, or 20")
    query = urlencode({"symbol": symbol, "limit": limit})
    payload = _read_json(
        f"https://fapi.binance.com/fapi/v1/depth?{query}", timeout=timeout, weight=2
    )
    try:
        return DepthExecutionSnapshot(
            symbol=symbol,
            venue="BINANCE_USDM",
            captured_at=datetime.now(timezone.utc),
            event_at=datetime.fromtimestamp(int(payload["E"]) / 1000, tz=timezone.utc),
            transaction_at=datetime.fromtimestamp(
                int(payload["T"]) / 1000, tz=timezone.utc
            ),
            last_update_id=int(payload["lastUpdateId"]),
            bids=tuple(DepthLevel(float(row[0]), float(row[1])) for row in payload["bids"]),
            asks=tuple(DepthLevel(float(row[0]), float(row[1])) for row in payload["asks"]),
            requested_limit=limit,
        )
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise ValueError("invalid depth execution snapshot response") from exc


def _read_json(url: str, *, timeout: float, weight: int) -> object:
    request = Request(url, headers={"User-Agent": "ict-futures-intelligence/1.0"})
    max_attempts = _REQUEST_POLICY.max_attempts if _REQUEST_POLICY else 1
    for attempt_number in range(1, max_attempts + 1):
        if _REQUEST_CIRCUIT is not None:
            try:
                _REQUEST_CIRCUIT.require_closed()
            except PublicRequestCircuitOpen:
                _REQUEST_TELEMETRY.record_circuit_rejection()
                raise
        if _REQUEST_BUDGET is not None:
            _REQUEST_BUDGET.acquire(weight)
            _REQUEST_TELEMETRY.record_budget(_REQUEST_BUDGET.snapshot())
        request_started_at = datetime.now(timezone.utc)
        _REQUEST_TELEMETRY.begin_attempt(observed_at=request_started_at)
        try:
            with urlopen(request, timeout=timeout) as response:
                date_header = response.headers.get("Date") if response.headers else None
                raw = response.read().decode("utf-8")
            payload = json.loads(raw)
        except HTTPError as exc:
            decision = (
                _REQUEST_POLICY.decide(
                    attempt_number=attempt_number,
                    http_status=int(exc.code),
                    retry_after=(
                        exc.headers.get("Retry-After") if exc.headers else None
                    ),
                    jitter_unit=_REQUEST_JITTER(),
                )
                if _REQUEST_POLICY
                else None
            )
            retry = bool(decision and decision.retry)
            circuit_seconds = decision.circuit_open_seconds if decision else 0.0
            _REQUEST_TELEMETRY.record_failure(
                category="HTTP",
                http_status=int(exc.code),
                date_header=exc.headers.get("Date") if exc.headers else None,
                request_started_at=request_started_at,
                retry_scheduled=retry,
                terminal=not retry,
                circuit_opened=circuit_seconds > 0,
            )
            if circuit_seconds > 0 and _REQUEST_CIRCUIT is not None:
                _REQUEST_CIRCUIT.open_for(circuit_seconds)
                raise PublicRequestCircuitOpen(
                    f"public request circuit opened after HTTP {exc.code}"
                ) from exc
            if retry and decision is not None:
                _REQUEST_SLEEP(decision.delay_seconds)
                continue
            raise
        except OSError:
            decision = (
                _REQUEST_POLICY.decide(
                    attempt_number=attempt_number,
                    network_error=True,
                    jitter_unit=_REQUEST_JITTER(),
                )
                if _REQUEST_POLICY
                else None
            )
            retry = bool(decision and decision.retry)
            _REQUEST_TELEMETRY.record_failure(
                category="NETWORK",
                request_started_at=request_started_at,
                retry_scheduled=retry,
                terminal=not retry,
            )
            if retry and decision is not None:
                _REQUEST_SLEEP(decision.delay_seconds)
                continue
            raise
        except (UnicodeDecodeError, json.JSONDecodeError):
            _REQUEST_TELEMETRY.record_failure(
                category="PARSE", request_started_at=request_started_at
            )
            raise
        except Exception:
            _REQUEST_TELEMETRY.record_failure(
                category="OTHER", request_started_at=request_started_at
            )
            raise
        _REQUEST_TELEMETRY.record_success(
            date_header=date_header, request_started_at=request_started_at
        )
        return payload
    raise AssertionError("unreachable public request loop")


def fetch_active_usdt_symbols(*, timeout: float = 10.0) -> list[str]:
    info = fetch_usdm_exchange_info(timeout=timeout)
    return [
        item["symbol"]
        for item in info.get("symbols", [])
        if item.get("status") == "TRADING" and item.get("quoteAsset") == "USDT"
    ]


def fetch_usdm_exchange_info(*, timeout: float = 10.0) -> dict:
    """Return the public USD-M exchange metadata through the shared boundary."""
    payload = _read_json(
        "https://fapi.binance.com/fapi/v1/exchangeInfo", timeout=timeout, weight=1
    )
    if not isinstance(payload, dict) or not isinstance(payload.get("symbols"), list):
        raise ValueError("invalid USD-M exchangeInfo response")
    return payload


def fetch_24h_tickers(*, timeout: float = 10.0) -> list[dict]:
    """Return the public USD-M 24-hour ticker array through the shared boundary."""
    payload = _read_json(
        "https://fapi.binance.com/fapi/v1/ticker/24hr", timeout=timeout, weight=40
    )
    if not isinstance(payload, list) or any(
        not isinstance(item, dict) for item in payload
    ):
        raise ValueError("invalid 24-hour ticker response")
    return payload


def fetch_price_steps(
    symbols: list[str] | tuple[str, ...] | None = None,
    *,
    timeout: float = 10.0,
) -> dict[str, Decimal]:
    """Return Binance PRICE_FILTER tick sizes for active USD-M symbols."""
    requested = {item.strip().upper() for item in symbols or () if item.strip()}
    info = _read_json(
        "https://fapi.binance.com/fapi/v1/exchangeInfo", timeout=timeout, weight=1
    )
    steps: dict[str, Decimal] = {}
    for item in info.get("symbols", []):
        symbol = str(item.get("symbol") or "").upper()
        if not symbol or (requested and symbol not in requested):
            continue
        price_filter = next(
            (
                value
                for value in item.get("filters", [])
                if value.get("filterType") == "PRICE_FILTER"
            ),
            None,
        )
        try:
            step = Decimal(str(price_filter["tickSize"]))
        except (InvalidOperation, KeyError, TypeError):
            continue
        if step > 0:
            steps[symbol] = step
    return steps


def fetch_historical_candles(
    symbol: str,
    interval: str = "15m",
    *,
    limit: int = 100,
    timeout: float = 10.0,
    now: datetime | None = None,
) -> list[Candlestick]:
    """Return only fully closed USD-M Futures klines in chronological order."""
    if interval not in _INTERVALS:
        raise ValueError("unsupported interval")
    if not 1 <= limit <= 1500:
        raise ValueError("limit must be between 1 and 1500")
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("symbol must not be empty")

    # Binance normally includes the currently forming bar, so request one
    # extra row and remove it through the close-time cutoff below.
    query = urlencode(
        {"symbol": symbol, "interval": interval, "limit": min(limit + 1, 1500)}
    )
    rows = _read_json(
        f"https://fapi.binance.com/fapi/v1/klines?{query}",
        timeout=timeout,
        weight=usdm_kline_request_weight(min(limit + 1, 1500)),
    )
    cutoff = now or datetime.now(timezone.utc)
    if cutoff.tzinfo is None or cutoff.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    cutoff = cutoff.astimezone(timezone.utc)

    candles: list[Candlestick] = []
    for row in rows:
        event_time = datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc)
        # Binance reports kline closeTime as the final millisecond inside the
        # interval.  The candle becomes usable on the following boundary.
        available_at = (
            datetime.fromtimestamp(int(row[6]) / 1000, tz=timezone.utc)
            + timedelta(milliseconds=1)
        )
        if available_at > cutoff:
            continue
        candles.append(
            Candlestick(
                symbol=symbol,
                timeframe=interval,
                event_time=event_time,
                available_at=available_at,
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
            )
        )
    return sorted(candles, key=lambda candle: candle.event_time)[-limit:]


def fetch_historical_candles_between(
    symbol: str,
    interval: str,
    *,
    start_at: datetime,
    end_at: datetime,
    timeout: float = 10.0,
) -> list[Candlestick]:
    """Return every closed kline in ``[start_at, end_at)`` using pagination.

    The explicit event-time bounds make this suitable for repairing a gap
    between a pinned research history and the recent live warm-up window.
    No forming bar is returned and pagination must advance by exactly one
    interval, so a malformed or stalled venue response fails closed.
    """
    if interval not in _INTERVALS:
        raise ValueError("unsupported interval")
    symbol = symbol.strip().upper()
    if not symbol:
        raise ValueError("symbol must not be empty")
    for name, value in (("start_at", start_at), ("end_at", end_at)):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(f"{name} must be timezone-aware")
    start_at = start_at.astimezone(timezone.utc)
    end_at = end_at.astimezone(timezone.utc)
    if start_at >= end_at:
        return []

    duration = _INTERVAL_DURATIONS[interval]
    cursor = start_at
    candles: list[Candlestick] = []
    while cursor < end_at:
        remaining = int((end_at - cursor) / duration)
        page_limit = min(1500, max(1, remaining))
        query = urlencode({
            "symbol": symbol,
            "interval": interval,
            "startTime": int(cursor.timestamp() * 1000),
            "endTime": int((end_at - timedelta(milliseconds=1)).timestamp() * 1000),
            "limit": page_limit,
        })
        rows = _read_json(
            f"https://fapi.binance.com/fapi/v1/klines?{query}",
            timeout=timeout,
            weight=usdm_kline_request_weight(page_limit),
        )
        page: list[Candlestick] = []
        for row in rows:
            event_time = datetime.fromtimestamp(int(row[0]) / 1000, tz=timezone.utc)
            available_at = (
                datetime.fromtimestamp(int(row[6]) / 1000, tz=timezone.utc)
                + timedelta(milliseconds=1)
            )
            if not start_at <= event_time < end_at or available_at > end_at:
                continue
            page.append(Candlestick(
                symbol=symbol,
                timeframe=interval,
                event_time=event_time,
                available_at=available_at,
                open=float(row[1]),
                high=float(row[2]),
                low=float(row[3]),
                close=float(row[4]),
                volume=float(row[5]),
            ))
        page.sort(key=lambda candle: candle.event_time)
        if not page:
            break
        candles.extend(page)
        next_cursor = page[-1].event_time + duration
        if next_cursor <= cursor:
            raise ValueError("historical kline pagination did not advance")
        cursor = next_cursor
        if len(rows) < page_limit:
            break

    unique = {item.event_time: item for item in candles}
    return [unique[key] for key in sorted(unique)]
