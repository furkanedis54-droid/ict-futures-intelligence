from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone

import pytest

from data.vps_staging_window import (
    create_start_attestation,
    evaluate_window_continuity,
    make_ledger_entry,
    runtime_snapshot_from_heartbeats,
    validate_ledger,
    validate_start_attestation,
)


UTC = timezone.utc
START = datetime(2026, 10, 2, 0, 0, tzinfo=UTC)
GENERATED = START - timedelta(minutes=5)
REVISION = "d" * 40


def policy() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-window-v1",
        "authority": "READ_ONLY_STAGING_WINDOW_ATTESTATION",
        "window_seconds": 172800,
        "maximum_start_lead_seconds": 900,
        "heartbeat_fresh_seconds": 900,
        "require_process_identity_continuity": True,
        "require_restart_count_continuity": True,
        "observation_only": True,
        "canonical_role_changed": False,
        "service_stop_authorized": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def runtime() -> dict:
    heartbeat_at = (GENERATED - timedelta(seconds=10)).isoformat()
    return {
        "heartbeat_generated_at": {
            "shadow": heartbeat_at,
            "derivatives": heartbeat_at,
        },
        "statuses": {
            "shadow": "FRESH",
            "strategy": "FRESH",
            "derivatives": "FRESH",
        },
        "processes": {
            "shadow_supervisor_pid": 10,
            "shadow_child_pid": 11,
            "derivatives_supervisor_pid": 20,
            "derivatives_child_pid": 21,
        },
        "restart_counts": {"shadow": 1, "derivatives": 0},
        "request_counters": {
            "shadow": {
                "attempt_count": 100,
                "http_418_count": 0,
                "http_429_count": 0,
                "terminal_failure_count": 0,
            },
            "derivatives": {
                "attempt_count": 200,
                "http_418_count": 0,
                "http_429_count": 0,
                "terminal_failure_count": 0,
            },
        },
        "watermarks": {
            "htf_market": "2026-10-01T22:00:00+00:00",
            "strategy": "2026-10-01T22:00:00+00:00",
            "derivatives": "2026-10-01T22:50:00+00:00",
        },
        "authority": {
            "observation_only": True,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def attestation(**overrides) -> dict:
    values = {
        "role": "LOCAL_CANONICAL",
        "host_id": "local-host",
        "revision": REVISION,
        "window_started_at": START,
        "generated_at": GENERATED,
        "runtime": runtime(),
        "policy": policy(),
    }
    values.update(overrides)
    return create_start_attestation(**values)


def continuity(start: dict, current: dict | None = None, **overrides) -> dict:
    values = {
        "attestation": start,
        "role": "LOCAL_CANONICAL",
        "host_id": "local-host",
        "revision": REVISION,
        "window_started_at": START,
        "window_ended_at": START + timedelta(hours=48),
        "current_runtime": current or runtime(),
        "policy": policy(),
    }
    values.update(overrides)
    return evaluate_window_continuity(**values)


def test_start_attestation_is_hash_bound_and_observation_only() -> None:
    result = attestation()
    validate_start_attestation(result)
    assert result["window"]["ended_at"] == (START + timedelta(hours=48)).isoformat()
    assert result["authority"]["real_orders"] is False
    assert len(result["attestation_sha256"]) == 64


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("generated_at", START - timedelta(minutes=16)),
        ("generated_at", START + timedelta(seconds=1)),
        ("window_started_at", START + timedelta(minutes=1)),
        ("role", "CANONICAL"),
        ("revision", "short"),
    ],
)
def test_invalid_start_identity_or_timing_fails(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        attestation(**{field: value})


def test_stale_heartbeat_fails_start() -> None:
    changed = runtime()
    changed["heartbeat_generated_at"]["shadow"] = (
        GENERATED - timedelta(minutes=16)
    ).isoformat()
    with pytest.raises(ValueError, match="stale"):
        attestation(runtime=changed)


def test_unsafe_or_stale_runtime_fails_start() -> None:
    changed = runtime()
    changed["statuses"]["strategy"] = "STALE"
    with pytest.raises(ValueError, match="FRESH"):
        attestation(runtime=changed)
    changed = runtime()
    changed["authority"]["real_orders"] = True
    with pytest.raises(ValueError, match="authority"):
        attestation(runtime=changed)


def test_ledger_chain_validates_two_windows() -> None:
    first_attestation = attestation()
    first = make_ledger_entry(
        first_attestation, sequence=1, previous_entry_sha256=None
    )
    later_runtime = runtime()
    later_generated = START + timedelta(days=3) - timedelta(minutes=5)
    later_runtime["heartbeat_generated_at"] = {
        "shadow": (later_generated - timedelta(seconds=10)).isoformat(),
        "derivatives": (later_generated - timedelta(seconds=10)).isoformat(),
    }
    second_attestation = attestation(
        window_started_at=START + timedelta(days=3),
        generated_at=later_generated,
        runtime=later_runtime,
    )
    second = make_ledger_entry(
        second_attestation,
        sequence=2,
        previous_entry_sha256=first["entry_sha256"],
    )
    validate_ledger([first, second])


def test_ledger_tamper_and_broken_chain_fail() -> None:
    first = make_ledger_entry(attestation(), sequence=1, previous_entry_sha256=None)
    tampered = deepcopy(first)
    tampered["host_id"] = "other"
    with pytest.raises(ValueError, match="hash"):
        validate_ledger([tampered])
    with pytest.raises(ValueError, match="predecessor"):
        make_ledger_entry(attestation(), sequence=2, previous_entry_sha256=None)


def test_continuity_returns_window_counter_deltas() -> None:
    start = attestation()
    current = runtime()
    current["request_counters"]["shadow"]["attempt_count"] += 20
    current["request_counters"]["derivatives"]["attempt_count"] += 40
    result = continuity(start, current)
    assert result["safe"] is True
    assert result["request_counter_deltas"]["shadow"]["attempt_count"] == 20


@pytest.mark.parametrize("failure", ("process", "restart", "counter", "identity"))
def test_continuity_fails_closed_on_drift(failure: str) -> None:
    start = attestation()
    current = runtime()
    overrides = {}
    if failure == "process":
        current["processes"]["shadow_child_pid"] += 1
    elif failure == "restart":
        current["restart_counts"]["derivatives"] += 1
    elif failure == "counter":
        current["request_counters"]["shadow"]["attempt_count"] -= 1
    else:
        overrides["revision"] = "e" * 40
    assert continuity(start, current, **overrides)["safe"] is False


def test_attestation_content_tamper_fails_hash_validation() -> None:
    changed = attestation()
    changed["baseline"]["processes"]["shadow_child_pid"] += 1
    with pytest.raises(ValueError, match="hash"):
        validate_start_attestation(changed)


def test_runtime_snapshot_extracts_supervisor_facts() -> None:
    shadow = {
        "generated_at": GENERATED.isoformat(),
        "authority": "OBSERVATION_ONLY",
        "supervisor_pid": 10,
        "collector_pid": 11,
        "restart_count": 1,
        "real_order_submission": False,
        "panel_health": {"status": "FRESH", "latest_complete_event_time": "x"},
        "strategy_pipeline_health": {
            "status": "FRESH", "latest_complete_event_time": "y"
        },
        "extended_soak_telemetry": {"requests": {
            "attempt_count": 1, "http_418_count": 0, "http_429_count": 0,
            "terminal_failure_count": 0,
        }},
    }
    derivatives = {
        "generated_at": GENERATED.isoformat(),
        "authority": "OBSERVATION_ONLY",
        "supervisor_pid": 20,
        "child_pid": 21,
        "restart_count": 0,
        "strategy_decisions": False,
        "paper_orders": False,
        "real_order_submission": False,
        "sidecar_health": {"status": "FRESH", "target_event_at": "z"},
        "extended_soak_telemetry": {"requests": {
            "attempt_count": 2, "http_418_count": 0, "http_429_count": 0,
            "terminal_failure_count": 0,
        }},
    }
    result = runtime_snapshot_from_heartbeats(shadow, derivatives)
    assert result["processes"]["derivatives_child_pid"] == 21
    assert result["watermarks"]["derivatives"] == "z"
    assert result["authority"]["real_orders"] is False


def test_policy_rejects_authority_or_continuity_weakening() -> None:
    unsafe = policy()
    unsafe["real_orders"] = True
    with pytest.raises(ValueError, match="real_orders"):
        attestation(policy=unsafe)
    unsafe = policy()
    unsafe["require_process_identity_continuity"] = False
    with pytest.raises(ValueError, match="process identity"):
        attestation(policy=unsafe)
