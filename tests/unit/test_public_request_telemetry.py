from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.message import Message
import json
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from adapters import binance_client
from adapters.public_request_telemetry import (
    PublicRequestTelemetryRecorder,
    read_public_request_telemetry,
)
from adapters.public_request_resilience import PublicRequestCircuitOpen


UTC = timezone.utc


@pytest.fixture(autouse=True)
def _reset_global_recorder():
    yield
    binance_client.configure_public_request_telemetry(None)


class _Response:
    def __init__(
        self,
        payload: object,
        *,
        date: str = "Sun, 28 Sep 2026 18:00:00 GMT",
    ) -> None:
        self._body = json.dumps(payload).encode("utf-8")
        self.headers = Message()
        self.headers["Date"] = date

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self) -> bytes:
        return self._body


def test_successful_public_request_persists_counters_clock_and_no_authority(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "request.json"
    binance_client.configure_public_request_telemetry(path)
    monkeypatch.setattr(
        binance_client,
        "urlopen",
        lambda *_a, **_k: _Response({"price": "123.45"}),
    )

    assert binance_client.fetch_current_price("BTCUSDT") == 123.45
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["requests"]["attempt_count"] == 1
    assert payload["requests"]["success_count"] == 1
    assert payload["requests"]["retry_policy"] == "NONE"
    assert payload["requests"]["rate_budget"]["status"] == "NOT_CONFIGURED"
    assert payload["clock"]["source"] == "HTTP_DATE_HEADER_COARSE"
    assert payload["clock"]["uncertainty_seconds"] >= 1.0
    assert payload["clock"]["round_trip_seconds"] >= 0.0
    assert payload["changes_request_behavior"] is False
    assert payload["changes_restart_decisions"] is False
    assert payload["real_order_submission"] is False


def test_http_429_and_network_failure_are_terminal_observations_without_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "request.json"
    binance_client.configure_public_request_telemetry(path)
    responses = [
        HTTPError("https://example.invalid", 429, "rate", Message(), None),
        URLError("offline"),
    ]

    def fail(*_args, **_kwargs):
        raise responses.pop(0)

    monkeypatch.setattr(binance_client, "urlopen", fail)
    with pytest.raises(HTTPError):
        binance_client.fetch_current_price("BTCUSDT")
    with pytest.raises(URLError):
        binance_client.fetch_current_price("BTCUSDT")

    requests = json.loads(path.read_text(encoding="utf-8"))["requests"]
    assert requests["attempt_count"] == 2
    assert requests["success_count"] == 0
    assert requests["http_429_count"] == 1
    assert requests["network_error_count"] == 1
    assert requests["network_retry_count"] == 0
    assert requests["terminal_failure_count"] == 2


def test_deployed_429_retry_is_bounded_weighted_and_truthfully_counted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "request.json"
    sleeps: list[float] = []
    binance_client.configure_public_request_telemetry(
        path,
        Path("configs/operations/htf_public_request_resilience_v1.json"),
        sleeper=sleeps.append,
        jitter=lambda: 0.0,
    )
    responses = [
        HTTPError(
            "https://example.invalid",
            429,
            "rate",
            {"Retry-After": "2"},
            None,
        ),
        _Response({"price": "123.45"}),
    ]
    def respond(*_args, **_kwargs):
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(binance_client, "urlopen", respond)

    assert binance_client.fetch_current_price("BTCUSDT") == 123.45
    payload = json.loads(path.read_text(encoding="utf-8"))
    requests = payload["requests"]
    assert payload["changes_request_behavior"] is True
    assert requests["retry_policy"] == "htf-public-request-resilience-v1"
    assert requests["attempt_count"] == 2
    assert requests["success_count"] == 1
    assert requests["http_429_count"] == 1
    assert requests["http_retry_count"] == 1
    assert requests["terminal_failure_count"] == 0
    assert requests["rate_budget"]["status"] == "CONFIGURED"
    assert requests["rate_budget"]["used_weight"] == 2
    assert sleeps == [2.0]


def test_deployed_budget_can_only_be_narrowed_for_an_isolated_sampler(
    tmp_path: Path,
) -> None:
    path = tmp_path / "request.json"
    config = Path("configs/operations/htf_public_request_resilience_v1.json")
    binance_client.configure_public_request_telemetry(
        path, config, maximum_request_weight_capacity=60
    )
    assert json.loads(path.read_text(encoding="utf-8"))["requests"]["rate_budget"]["capacity"] == 60

    with pytest.raises(ValueError, match="no larger than policy"):
        binance_client.configure_public_request_telemetry(
            path, config, maximum_request_weight_capacity=601
        )


def test_deployed_network_retry_exhaustion_is_terminal_only_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "request.json"
    sleeps: list[float] = []
    binance_client.configure_public_request_telemetry(
        path,
        Path("configs/operations/htf_public_request_resilience_v1.json"),
        sleeper=sleeps.append,
        jitter=lambda: 0.0,
    )
    monkeypatch.setattr(
        binance_client, "urlopen", lambda *_a, **_k: (_ for _ in ()).throw(URLError("offline"))
    )

    with pytest.raises(URLError):
        binance_client.fetch_current_price("BTCUSDT")
    requests = json.loads(path.read_text(encoding="utf-8"))["requests"]
    assert requests["attempt_count"] == 3
    assert requests["network_error_count"] == 3
    assert requests["network_retry_count"] == 2
    assert requests["terminal_failure_count"] == 1
    assert sleeps == [1.0, 2.0]


def test_deployed_418_opens_circuit_and_blocks_followup_without_venue_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "request.json"
    clock = [0.0]
    calls = 0
    binance_client.configure_public_request_telemetry(
        path,
        Path("configs/operations/htf_public_request_resilience_v1.json"),
        monotonic=lambda: clock[0],
        jitter=lambda: 0.0,
    )

    def banned(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        raise HTTPError(
            "https://example.invalid",
            418,
            "banned",
            {"Retry-After": "120"},
            None,
        )

    monkeypatch.setattr(binance_client, "urlopen", banned)
    with pytest.raises(PublicRequestCircuitOpen):
        binance_client.fetch_current_price("BTCUSDT")
    with pytest.raises(PublicRequestCircuitOpen):
        binance_client.fetch_current_price("ETHUSDT")

    requests = json.loads(path.read_text(encoding="utf-8"))["requests"]
    assert calls == 1
    assert requests["attempt_count"] == 1
    assert requests["http_418_count"] == 1
    assert requests["circuit_open_count"] == 1
    assert requests["circuit_rejection_count"] == 1
    assert requests["terminal_failure_count"] == 2


def test_reader_checks_pid_freshness_and_authority(tmp_path: Path) -> None:
    path = tmp_path / "request.json"
    recorder = PublicRequestTelemetryRecorder(
        path, process_id=42, launch_id="launch-1"
    )
    now = datetime.now(UTC)
    available = read_public_request_telemetry(
        path, expected_launch_id="launch-1", now=now, stale_after_seconds=120
    )
    assert available["status"] == "AVAILABLE"

    mismatch = read_public_request_telemetry(
        path, expected_launch_id="launch-2", now=now, stale_after_seconds=120
    )
    assert mismatch["status"] == "LAUNCH_MISMATCH"
    stale = read_public_request_telemetry(
        path,
        expected_launch_id="launch-1",
        now=now + timedelta(seconds=121),
        stale_after_seconds=120,
    )
    assert stale["status"] == "STALE"

    payload = recorder.snapshot(now=now)
    payload["real_order_submission"] = True
    path.write_text(json.dumps(payload), encoding="utf-8")
    unsafe = read_public_request_telemetry(
        path, expected_launch_id="launch-1", now=now, stale_after_seconds=120
    )
    assert unsafe["status"] == "INVALID"

    payload["real_order_submission"] = False
    payload["requests"]["attempt_count"] = "one"
    path.write_text(json.dumps(payload), encoding="utf-8")
    malformed = read_public_request_telemetry(
        path, expected_launch_id="launch-1", now=now, stale_after_seconds=120
    )
    assert malformed["status"] == "INVALID"


def test_clock_age_is_reported_as_stale_without_restart_authority() -> None:
    from adapters.operational_telemetry import (
        ExtendedSoakPolicy,
        build_extended_soak_telemetry,
    )

    now = datetime(2026, 9, 28, 18, tzinfo=UTC)
    result = build_extended_soak_telemetry(
        now=now,
        policy=ExtendedSoakPolicy(1000, 100, 120, 2.0, False),
        process_metrics={
            "status": "AVAILABLE",
            "pid": 1,
            "rss_bytes": 10,
            "handle_count": 2,
        },
        stream_observed_at={"market": now},
        request_metrics={
            "http_418_count": 0,
            "http_429_count": 0,
            "terminal_failure_count": 0,
        },
        clock_offset_seconds=0.5,
        clock_source="HTTP_DATE_HEADER_COARSE",
        clock_observed_at=now - timedelta(seconds=121),
        clock_uncertainty_seconds=1.0,
    )
    assert result["clock"]["status"] == "STALE"
    assert result["clock"]["age_seconds"] == 121
    assert result["clock"]["effective_absolute_offset_seconds"] == 0.0
    assert "CLOCK_OFFSET_STALE" in result["reason_codes"]
    assert result["changes_restart_decisions"] is False
    assert result["real_order_submission"] is False


def test_coarse_clock_uncertainty_prevents_quantization_false_warning() -> None:
    from adapters.operational_telemetry import (
        ExtendedSoakPolicy,
        build_extended_soak_telemetry,
    )

    now = datetime(2026, 9, 28, 18, tzinfo=UTC)
    common = {
        "now": now,
        "policy": ExtendedSoakPolicy(1000, 100, 120, 2.0, True),
        "process_metrics": {
            "status": "AVAILABLE", "pid": 1, "rss_bytes": 10, "handle_count": 2
        },
        "stream_observed_at": {"market": now},
        "request_metrics": {
            "http_418_count": 0, "http_429_count": 0, "terminal_failure_count": 0
        },
        "clock_source": "HTTP_DATE_HEADER_COARSE",
        "clock_observed_at": now,
        "clock_uncertainty_seconds": 1.0,
    }
    within = build_extended_soak_telemetry(
        **common, clock_offset_seconds=-2.5
    )
    assert within["clock"]["status"] == "WITHIN_LIMIT"
    assert within["clock"]["effective_absolute_offset_seconds"] == 1.5

    outside = build_extended_soak_telemetry(
        **common, clock_offset_seconds=-3.1
    )
    assert outside["clock"]["status"] == "OUT_OF_BOUNDS"
    assert outside["clock"]["effective_absolute_offset_seconds"] == pytest.approx(2.1)
