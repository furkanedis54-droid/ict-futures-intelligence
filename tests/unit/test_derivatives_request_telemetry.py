from __future__ import annotations

from email.utils import format_datetime
from datetime import datetime, timezone
from urllib.error import HTTPError

from adapters.binance_derivatives_sidecar import (
    BinanceDerivativesPublicClient,
    WeightedRateBudget,
)


class _Response:
    def __init__(self, body: bytes, headers: dict[str, str]) -> None:
        self.body = body
        self.headers = headers

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


def test_client_exposes_success_clock_and_budget_telemetry() -> None:
    server_at = datetime.now(timezone.utc).replace(microsecond=0)

    def opener(*_args: object, **_kwargs: object) -> _Response:
        return _Response(
            b"[]",
            {
                "Content-Type": "application/json",
                "Date": format_datetime(server_at, usegmt=True),
            },
        )

    client = BinanceDerivativesPublicClient(
        budget=WeightedRateBudget(10, 60),
        opener=opener,
    )
    payload = client.get("/test", {}, weight=1)
    telemetry = client.telemetry_snapshot()

    assert payload.server_date_at == server_at
    assert telemetry["attempt_count"] == 1
    assert telemetry["success_count"] == 1
    assert telemetry["terminal_failure_count"] == 0
    assert telemetry["clock_source"] == "HTTP_DATE_HEADER_COARSE"
    assert telemetry["clock_offset_seconds"] is not None
    assert telemetry["rate_budget"]["used_weight"] == 1


def test_client_counts_429_retry_without_hiding_success() -> None:
    calls = 0
    sleeps: list[float] = []

    def opener(*_args: object, **_kwargs: object) -> _Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise HTTPError(
                "https://example.invalid",
                429,
                "rate limited",
                {"Retry-After": "0"},
                None,
            )
        return _Response(b"[]", {"Content-Type": "application/json"})

    client = BinanceDerivativesPublicClient(
        budget=WeightedRateBudget(10, 60),
        opener=opener,
        sleeper=sleeps.append,
    )
    client.get("/test", {}, weight=1)
    telemetry = client.telemetry_snapshot()

    assert telemetry["attempt_count"] == 2
    assert telemetry["success_count"] == 1
    assert telemetry["http_429_count"] == 1
    assert telemetry["terminal_failure_count"] == 0
    assert len(sleeps) == 1
