"""Process-local public REST request telemetry with atomic persistence.

The recorder observes the configured public-data resilience boundary. It never
contains URLs/query values and has no strategy, restart, account, or order
authority.
"""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import json
from math import isfinite
import os
from pathlib import Path
from threading import Lock
from typing import Any


SCHEMA_VERSION = 2
CLOCK_SOURCE = "HTTP_DATE_HEADER_COARSE"
DEPLOYED_RETRY_POLICY = "htf-public-request-resilience-v1"


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("request telemetry timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


class PublicRequestTelemetryRecorder:
    """Thread-safe cumulative counters for one collector process."""

    def __init__(
        self,
        path: Path | None,
        *,
        process_id: int | None = None,
        launch_id: str | None = None,
        retry_policy: str = "NONE",
        rate_budget: dict[str, Any] | None = None,
        changes_request_behavior: bool = False,
    ) -> None:
        self.path = path
        self.process_id = int(process_id if process_id is not None else os.getpid())
        self.launch_id = str(
            launch_id
            if launch_id is not None
            else os.environ.get(
                "ICT_HTF_REQUEST_TELEMETRY_LAUNCH_ID", "UNSCOPED"
            )
        )
        if not self.launch_id or len(self.launch_id) > 128:
            raise ValueError("launch_id must contain 1-128 characters")
        if changes_request_behavior:
            if retry_policy != DEPLOYED_RETRY_POLICY:
                raise ValueError("deployed request behavior requires known policy")
            if not isinstance(rate_budget, dict) or rate_budget.get("status") != "CONFIGURED":
                raise ValueError("deployed request behavior requires configured budget")
        elif retry_policy != "NONE" or rate_budget is not None:
            raise ValueError("inactive request behavior cannot advertise a policy")
        self.changes_request_behavior = changes_request_behavior
        self._lock = Lock()
        self._requests: dict[str, Any] = {
            "attempt_count": 0,
            "success_count": 0,
            "http_418_count": 0,
            "http_429_count": 0,
            "other_http_error_count": 0,
            "network_error_count": 0,
            "network_retry_count": 0,
            "http_retry_count": 0,
            "circuit_open_count": 0,
            "circuit_rejection_count": 0,
            "terminal_failure_count": 0,
            "response_parse_failure_count": 0,
            "last_attempt_at": None,
            "last_success_at": None,
            "last_failure_at": None,
            "retry_policy": retry_policy,
            "rate_budget": dict(rate_budget) if rate_budget is not None else {
                "status": "NOT_CONFIGURED",
                "budget_wait_count": 0,
                "budget_wait_seconds": 0.0,
            },
        }
        self._clock: dict[str, Any] = {
            "status": "UNAVAILABLE",
            "offset_seconds": None,
            "source": None,
            "server_date_at": None,
            "observed_at": None,
            "uncertainty_seconds": None,
            "round_trip_seconds": None,
        }
        with self._lock:
            self._persist(datetime.now(timezone.utc))

    def _payload(self, now: datetime) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "generated_at": _utc(now).isoformat(),
            "process_id": self.process_id,
            "launch_id": self.launch_id,
            "requests": dict(self._requests),
            "clock": dict(self._clock),
            "authority": "OBSERVATION_ONLY",
            "request_scope": "BINANCE_USDM_PUBLIC_MARKET_DATA_GET_ONLY",
            "changes_request_behavior": self.changes_request_behavior,
            "changes_restart_decisions": False,
            "real_order_submission": False,
        }

    def _persist(self, now: datetime) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(
            json.dumps(self._payload(now), indent=2, sort_keys=True),
            encoding="utf-8",
        )
        os.replace(temporary, self.path)

    def _observe_clock(
        self,
        date_header: str | None,
        observed_at: datetime,
        request_started_at: datetime | None,
    ) -> None:
        if not date_header:
            return
        try:
            server_at = parsedate_to_datetime(date_header)
            if server_at.tzinfo is None or server_at.utcoffset() is None:
                server_at = server_at.replace(tzinfo=timezone.utc)
            server_at = server_at.astimezone(timezone.utc)
        except (TypeError, ValueError, OverflowError):
            return
        observed_at = _utc(observed_at)
        started_at = _utc(request_started_at or observed_at)
        round_trip_seconds = max(0.0, (observed_at - started_at).total_seconds())
        local_midpoint = started_at + (observed_at - started_at) / 2
        self._clock = {
            "status": "AVAILABLE",
            "offset_seconds": (server_at - local_midpoint).total_seconds(),
            "source": CLOCK_SOURCE,
            "server_date_at": server_at.isoformat(),
            "observed_at": observed_at.isoformat(),
            # HTTP Date is quantized to whole seconds. Half the observed RTT
            # adds a conservative transport bound around the local midpoint.
            "uncertainty_seconds": 1.0 + round_trip_seconds / 2.0,
            "round_trip_seconds": round_trip_seconds,
        }

    def begin_attempt(self, *, observed_at: datetime | None = None) -> None:
        now = _utc(observed_at or datetime.now(timezone.utc))
        with self._lock:
            self._requests["attempt_count"] += 1
            self._requests["last_attempt_at"] = now.isoformat()
            self._persist(now)

    def record_budget(
        self,
        snapshot: dict[str, Any],
        *,
        observed_at: datetime | None = None,
    ) -> None:
        now = _utc(observed_at or datetime.now(timezone.utc))
        if snapshot.get("status") != "CONFIGURED":
            raise ValueError("rate budget snapshot must be CONFIGURED")
        with self._lock:
            self._requests["rate_budget"] = dict(snapshot)
            self._persist(now)

    def record_circuit_rejection(
        self, *, observed_at: datetime | None = None
    ) -> None:
        now = _utc(observed_at or datetime.now(timezone.utc))
        with self._lock:
            self._requests["circuit_rejection_count"] += 1
            self._requests["terminal_failure_count"] += 1
            self._requests["last_failure_at"] = now.isoformat()
            self._persist(now)

    def record_success(
        self,
        *,
        date_header: str | None,
        observed_at: datetime | None = None,
        request_started_at: datetime | None = None,
    ) -> None:
        now = _utc(observed_at or datetime.now(timezone.utc))
        with self._lock:
            self._requests["success_count"] += 1
            self._requests["last_success_at"] = now.isoformat()
            self._observe_clock(date_header, now, request_started_at)
            self._persist(now)

    def record_failure(
        self,
        *,
        category: str,
        http_status: int | None = None,
        date_header: str | None = None,
        observed_at: datetime | None = None,
        request_started_at: datetime | None = None,
        retry_scheduled: bool = False,
        terminal: bool = True,
        circuit_opened: bool = False,
    ) -> None:
        now = _utc(observed_at or datetime.now(timezone.utc))
        with self._lock:
            if http_status == 418:
                self._requests["http_418_count"] += 1
            elif http_status == 429:
                self._requests["http_429_count"] += 1
            elif http_status is not None:
                self._requests["other_http_error_count"] += 1
            if category == "NETWORK":
                self._requests["network_error_count"] += 1
                if retry_scheduled:
                    self._requests["network_retry_count"] += 1
            elif category == "PARSE":
                self._requests["response_parse_failure_count"] += 1
            if retry_scheduled and category != "NETWORK":
                self._requests["http_retry_count"] += 1
            if circuit_opened:
                self._requests["circuit_open_count"] += 1
            if terminal:
                self._requests["terminal_failure_count"] += 1
            self._requests["last_failure_at"] = now.isoformat()
            self._observe_clock(date_header, now, request_started_at)
            self._persist(now)

    def snapshot(self, *, now: datetime | None = None) -> dict[str, Any]:
        with self._lock:
            return self._payload(now or datetime.now(timezone.utc))


def read_public_request_telemetry(
    path: Path,
    *,
    expected_launch_id: str,
    now: datetime,
    stale_after_seconds: int,
) -> dict[str, Any]:
    """Read and validate a collector snapshot without affecting supervision."""
    if stale_after_seconds <= 0:
        raise ValueError("stale_after_seconds must be positive")
    base = {
        "status": "MISSING",
        "authority": "OBSERVATION_ONLY",
        "changes_restart_decisions": False,
        "real_order_submission": False,
    }
    if not path.exists():
        return base
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        generated_at = datetime.fromisoformat(
            str(payload["generated_at"]).replace("Z", "+00:00")
        )
        generated_at = _utc(generated_at)
        if payload.get("schema_version") != SCHEMA_VERSION:
            raise ValueError("unsupported schema")
        if payload.get("authority") != "OBSERVATION_ONLY":
            raise ValueError("unsafe authority")
        changes_request_behavior = payload.get("changes_request_behavior")
        if not isinstance(changes_request_behavior, bool):
            raise ValueError("changes_request_behavior must be boolean")
        if payload.get("changes_restart_decisions") is not False:
            raise ValueError("restart authority present")
        if payload.get("real_order_submission") is not False:
            raise ValueError("order authority present")
        if not isinstance(payload.get("requests"), dict):
            raise ValueError("requests must be an object")
        if not isinstance(payload.get("clock"), dict):
            raise ValueError("clock must be an object")
        if payload.get("request_scope") != "BINANCE_USDM_PUBLIC_MARKET_DATA_GET_ONLY":
            raise ValueError("unsafe request scope")
        requests = payload["requests"]
        rate_budget = requests.get("rate_budget")
        if not isinstance(rate_budget, dict):
            raise ValueError("rate_budget must be an object")
        if changes_request_behavior:
            if requests.get("retry_policy") != DEPLOYED_RETRY_POLICY:
                raise ValueError("unsupported deployed retry policy")
            if rate_budget.get("status") != "CONFIGURED":
                raise ValueError("deployed request budget is not configured")
        elif requests.get("retry_policy") != "NONE" or rate_budget.get("status") != "NOT_CONFIGURED":
            raise ValueError("inactive request behavior is inconsistent")
        counters = (
            "attempt_count",
            "success_count",
            "http_418_count",
            "http_429_count",
            "other_http_error_count",
            "network_error_count",
            "network_retry_count",
            "http_retry_count",
            "circuit_open_count",
            "circuit_rejection_count",
            "terminal_failure_count",
            "response_parse_failure_count",
        )
        if any(
            not isinstance(payload["requests"].get(name), int)
            or isinstance(payload["requests"].get(name), bool)
            or payload["requests"][name] < 0
            for name in counters
        ):
            raise ValueError("request counters must be non-negative integers")
        clock = payload["clock"]
        if clock.get("offset_seconds") is not None:
            offset = float(clock["offset_seconds"])
            if not isfinite(offset):
                raise ValueError("clock offset must be finite")
            uncertainty = float(clock["uncertainty_seconds"])
            round_trip = float(clock["round_trip_seconds"])
            if not isfinite(uncertainty) or uncertainty < 1.0:
                raise ValueError("clock uncertainty must be finite and at least one")
            if not isfinite(round_trip) or round_trip < 0:
                raise ValueError("round trip must be finite and non-negative")
            if clock.get("source") != CLOCK_SOURCE:
                raise ValueError("unsupported clock source")
            observed_at = datetime.fromisoformat(
                str(clock["observed_at"]).replace("Z", "+00:00")
            )
            _utc(observed_at)
        process_id = int(payload["process_id"])
        if process_id <= 0:
            raise ValueError("process_id must be positive")
        launch_id = str(payload["launch_id"])
        if not launch_id or len(launch_id) > 128:
            raise ValueError("invalid launch_id")
        age = max(0.0, (_utc(now) - generated_at).total_seconds())
        status = (
            "LAUNCH_MISMATCH"
            if launch_id != expected_launch_id
            else "STALE"
            if age > stale_after_seconds
            else "AVAILABLE"
        )
        return {
            **payload,
            "status": status,
            "age_seconds": age,
            "expected_launch_id": expected_launch_id,
        }
    except (KeyError, OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {
            **base,
            "status": "INVALID",
            "error": f"{type(exc).__name__}: {exc}",
        }
