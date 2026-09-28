"""Public-market request resilience primitives and validated policy loading.

This module owns the HTF rate-budget, retry, circuit-breaker, and recovery-queue
semantics. It has no strategy, restart, notification, account, order, or
execution authority.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
from threading import Lock
import time
from typing import Callable, Iterable


class PublicRequestCircuitOpen(RuntimeError):
    """Raised when public REST traffic must remain fail-closed."""


class RecoveryQueueFull(RuntimeError):
    """Raised instead of silently dropping a symbol from recovery."""


@dataclass(frozen=True, slots=True)
class RetryDecision:
    retry: bool
    delay_seconds: float
    circuit_open_seconds: float
    reason: str


@dataclass(frozen=True, slots=True)
class PublicRequestResilienceConfig:
    policy_version: str
    request_weight_capacity: int
    request_weight_window_seconds: float
    retry_policy: "PublicRequestPolicy"
    recovery_max_pending_symbols: int
    recovery_batch_size: int


@dataclass(frozen=True, slots=True)
class PublicRequestPolicy:
    """Bounded policy for idempotent public GET requests only."""

    max_attempts: int = 3
    base_backoff_seconds: float = 1.0
    max_local_backoff_seconds: float = 8.0
    max_jitter_seconds: float = 0.25
    default_418_circuit_seconds: float = 120.0
    max_retry_after_seconds: float = 259_200.0

    def __post_init__(self) -> None:
        values = (
            self.base_backoff_seconds,
            self.max_local_backoff_seconds,
            self.max_jitter_seconds,
            self.default_418_circuit_seconds,
            self.max_retry_after_seconds,
        )
        if self.max_attempts <= 0:
            raise ValueError("max_attempts must be positive")
        if any(not isfinite(value) or value < 0 for value in values):
            raise ValueError("retry timings must be finite and non-negative")
        if self.base_backoff_seconds <= 0 or self.max_local_backoff_seconds <= 0:
            raise ValueError("backoff timings must be positive")
        if self.default_418_circuit_seconds <= 0:
            raise ValueError("default 418 circuit duration must be positive")
        if self.max_retry_after_seconds < self.default_418_circuit_seconds:
            raise ValueError("maximum Retry-After must cover the default circuit")

    @staticmethod
    def _retry_after(value: str | None) -> float | None:
        if value is None:
            return None
        try:
            seconds = float(value.strip())
        except (AttributeError, TypeError, ValueError):
            return None
        return seconds if isfinite(seconds) and seconds >= 0 else None

    def decide(
        self,
        *,
        attempt_number: int,
        http_status: int | None = None,
        network_error: bool = False,
        retry_after: str | None = None,
        jitter_unit: float = 0.0,
    ) -> RetryDecision:
        """Return a deterministic decision for one failed public GET attempt.

        ``attempt_number`` is one-based.  Jitter is injected as a unit value so
        tests and replays never depend on global randomness.
        """
        if not 1 <= attempt_number <= self.max_attempts:
            raise ValueError("attempt_number must fit inside max_attempts")
        if not 0.0 <= jitter_unit <= 1.0 or not isfinite(jitter_unit):
            raise ValueError("jitter_unit must be finite and between zero and one")
        if network_error and http_status is not None:
            raise ValueError("a failure cannot be both network and HTTP")

        server_delay = self._retry_after(retry_after)
        if http_status == 418:
            circuit = server_delay or self.default_418_circuit_seconds
            if circuit > self.max_retry_after_seconds:
                circuit = self.max_retry_after_seconds
                reason = "HTTP_418_RETRY_AFTER_OUT_OF_POLICY"
            else:
                reason = "HTTP_418_CIRCUIT_OPEN"
            return RetryDecision(False, 0.0, circuit, reason)

        transient = network_error or http_status in {408, 429} or (
            http_status is not None and 500 <= http_status <= 599
        )
        if not transient:
            return RetryDecision(False, 0.0, 0.0, "NON_RETRYABLE_FAILURE")
        if attempt_number >= self.max_attempts:
            return RetryDecision(False, 0.0, 0.0, "ATTEMPTS_EXHAUSTED")

        local_delay = min(
            self.max_local_backoff_seconds,
            self.base_backoff_seconds * (2 ** (attempt_number - 1)),
        ) + self.max_jitter_seconds * jitter_unit
        if http_status == 429 and server_delay is not None:
            if server_delay > self.max_retry_after_seconds:
                return RetryDecision(
                    False,
                    0.0,
                    self.max_retry_after_seconds,
                    "HTTP_429_RETRY_AFTER_OUT_OF_POLICY",
                )
            return RetryDecision(
                True,
                max(local_delay, server_delay),
                0.0,
                "HTTP_429_RETRY_AFTER",
            )
        reason = "NETWORK_BACKOFF" if network_error else "HTTP_BACKOFF"
        return RetryDecision(True, local_delay, 0.0, reason)


class WeightedRequestBudget:
    """Serialized sliding-window budget safe for concurrent HTF worker threads."""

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
        self._acquire_lock = Lock()
        self._state_lock = Lock()
        self.wait_count = 0
        self.total_wait_seconds = 0.0

    def acquire(self, weight: int) -> float:
        if weight <= 0 or weight > self.capacity:
            raise ValueError("request weight must fit inside the rate budget")
        waited = 0.0
        # Holding the acquire lock through a required wait intentionally
        # serializes a recovery burst; concurrent warm-up workers cannot form a
        # wake-up herd. The shorter state lock remains available to telemetry.
        with self._acquire_lock:
            while True:
                with self._state_lock:
                    now = self._monotonic()
                    while (
                        self._events
                        and now - self._events[0][0] >= self.window_seconds
                    ):
                        _, expired = self._events.popleft()
                        self._used -= expired
                    if self._used + weight <= self.capacity:
                        self._events.append((now, weight))
                        self._used += weight
                        return waited
                    delay = max(
                        self.window_seconds - (now - self._events[0][0]),
                        0.001,
                    )
                    self.wait_count += 1
                    self.total_wait_seconds += delay
                    waited += delay
                self._sleep(delay)

    def snapshot(self) -> dict[str, int | float | str]:
        with self._state_lock:
            return {
                "status": "CONFIGURED",
                "capacity": self.capacity,
                "window_seconds": self.window_seconds,
                "used_weight": self._used,
                "budget_wait_count": self.wait_count,
                "budget_wait_seconds": self.total_wait_seconds,
            }


class PublicRequestCircuitBreaker:
    def __init__(
        self,
        *,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._monotonic = monotonic
        self._open_until = 0.0
        self._lock = Lock()

    def open_for(self, seconds: float) -> None:
        if not isfinite(seconds) or seconds <= 0:
            raise ValueError("circuit duration must be finite and positive")
        with self._lock:
            self._open_until = max(self._open_until, self._monotonic() + seconds)

    def remaining_seconds(self) -> float:
        with self._lock:
            return max(0.0, self._open_until - self._monotonic())

    def require_closed(self) -> None:
        remaining = self.remaining_seconds()
        if remaining > 0:
            raise PublicRequestCircuitOpen(
                f"public request circuit remains open for {remaining:.3f}s"
            )


class SerializedRecoveryQueue:
    """Bounded FIFO that deduplicates symbols without silently dropping work."""

    def __init__(self, max_pending: int) -> None:
        if max_pending <= 0:
            raise ValueError("max_pending must be positive")
        self.max_pending = max_pending
        self._pending: deque[str] = deque()
        self._members: set[str] = set()
        self._lock = Lock()
        self.duplicate_count = 0

    def enqueue(self, symbols: Iterable[str]) -> int:
        added = 0
        with self._lock:
            for raw in symbols:
                symbol = raw.strip().upper()
                if not symbol:
                    raise ValueError("recovery symbol must not be empty")
                if symbol in self._members:
                    self.duplicate_count += 1
                    continue
                if len(self._pending) >= self.max_pending:
                    raise RecoveryQueueFull(
                        "recovery queue capacity reached; no symbol was dropped"
                    )
                self._pending.append(symbol)
                self._members.add(symbol)
                added += 1
        return added

    def pop(self) -> str | None:
        with self._lock:
            if not self._pending:
                return None
            symbol = self._pending.popleft()
            self._members.remove(symbol)
            return symbol

    def snapshot(self) -> dict[str, int | str]:
        with self._lock:
            return {
                "mode": "SERIAL_FIFO_DEDUPLICATED",
                "max_pending": self.max_pending,
                "pending_count": len(self._pending),
                "duplicate_count": self.duplicate_count,
            }


def usdm_kline_request_weight(limit: int) -> int:
    """Return the documented USD-M kline weight for a requested LIMIT."""
    if not 1 <= limit <= 1500:
        raise ValueError("kline limit must be between 1 and 1500")
    if limit < 100:
        return 1
    if limit < 500:
        return 2
    if limit <= 1000:
        return 5
    return 10


def load_public_request_resilience_config(
    path: Path,
) -> PublicRequestResilienceConfig:
    """Load the exact public-data policy and reject any added authority."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("unsupported public request resilience schema")
    if payload.get("policy_version") != "htf-public-request-resilience-v1":
        raise ValueError("unsupported public request resilience policy_version")
    if payload.get("status") != "ACTIVE":
        raise ValueError("public request resilience policy must be ACTIVE")
    if payload.get("scope") != "BINANCE_USDM_PUBLIC_MARKET_DATA_GET_ONLY":
        raise ValueError("public request resilience scope is unsafe")
    if payload.get("deployment_enabled") is not True:
        raise ValueError("public request resilience deployment is disabled")
    closed_flags = (
        "changes_strategy_decisions",
        "changes_restart_decisions",
        "account_or_order_budget",
        "real_order_submission",
    )
    if any(payload.get(name) is not False for name in closed_flags):
        raise ValueError("public request resilience gained forbidden authority")

    capacity = int(payload["request_weight_capacity"])
    window = float(payload["request_weight_window_seconds"])
    if capacity <= 0 or window <= 0:
        raise ValueError("request weight budget must be positive")
    recovery = payload.get("recovery_queue")
    if not isinstance(recovery, dict):
        raise ValueError("recovery_queue must be an object")
    if recovery.get("mode") != "SERIAL_FIFO_DEDUPLICATED":
        raise ValueError("unsupported recovery queue mode")
    if recovery.get("overflow") != "FAIL_VISIBLE_NO_DROP":
        raise ValueError("recovery queue must fail visibly on overflow")
    max_pending = int(recovery["max_pending_symbols"])
    batch_size = int(recovery["batch_size"])
    if max_pending <= 0 or batch_size != 1:
        raise ValueError("recovery must be positive and one-at-a-time")

    return PublicRequestResilienceConfig(
        policy_version=str(payload["policy_version"]),
        request_weight_capacity=capacity,
        request_weight_window_seconds=window,
        retry_policy=PublicRequestPolicy(
            max_attempts=int(payload["max_attempts"]),
            base_backoff_seconds=float(payload["base_backoff_seconds"]),
            max_local_backoff_seconds=float(payload["max_local_backoff_seconds"]),
            max_jitter_seconds=float(payload["max_jitter_seconds"]),
            default_418_circuit_seconds=float(
                payload["default_418_circuit_seconds"]
            ),
            max_retry_after_seconds=float(payload["max_retry_after_seconds"]),
        ),
        recovery_max_pending_symbols=max_pending,
        recovery_batch_size=batch_size,
    )
