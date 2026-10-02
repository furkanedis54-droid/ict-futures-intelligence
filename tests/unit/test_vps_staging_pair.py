from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from data.vps_staging_pair import (
    build_host_proposal,
    evaluate_pair_plan,
    validate_pair_plan_for_host,
)


UTC = timezone.utc
NOW = datetime(2026, 10, 2, 11, 55, tzinfo=UTC)
START = datetime(2026, 10, 2, 12, 0, tzinfo=UTC)
REVISION = "a" * 40
HEALTH_HASH = hashlib.sha256(b"health").hexdigest()


def window_policy() -> dict:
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


def pair_policy() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-pair-v1",
        "authority": "READ_ONLY_STAGING_PAIR_PLAN",
        "window_seconds": 172800,
        "maximum_proposal_age_seconds": 120,
        "maximum_vps_health_age_seconds": 300,
        "vps_post_activation_health_path": "artifacts/vps/staging_post_activation_health_v1.json",
        "observation_only": True,
        "start_attestations_authorized": False,
        "service_start_authorized": False,
        "canonical_role_changed": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def runtime(seed: int) -> dict:
    heartbeat = (NOW - timedelta(seconds=5)).isoformat()
    counters = {
        "attempt_count": 100,
        "http_418_count": 0,
        "http_429_count": 0,
        "terminal_failure_count": 0,
    }
    return {
        "heartbeat_generated_at": {
            "shadow": heartbeat,
            "derivatives": heartbeat,
        },
        "statuses": {
            "shadow": "FRESH", "strategy": "FRESH", "derivatives": "FRESH"
        },
        "processes": {
            "shadow_supervisor_pid": seed + 1,
            "shadow_child_pid": seed + 2,
            "derivatives_supervisor_pid": seed + 3,
            "derivatives_child_pid": seed + 4,
        },
        "restart_counts": {"shadow": 0, "derivatives": 0},
        "request_counters": {
            "shadow": dict(counters), "derivatives": dict(counters)
        },
        "watermarks": {
            "htf_market": "x", "strategy": "y", "derivatives": "z"
        },
        "authority": {
            "observation_only": True,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def staging_health(revision: str = REVISION, generated_at: datetime = NOW) -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-post-activation-health-v1",
        "generated_at": (generated_at - timedelta(seconds=30)).isoformat(),
        "status": "READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW",
        "software": {"current_revision": revision},
        "authority": {
            "safe": True,
            "commands_executed": False,
            "staging_window_authorized": False,
            "canonical_role_change_authorized": False,
            "local_service_stop_authorized": False,
            "data_migration_authorized": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def proposal(role: str, host: str, seed: int = 10) -> dict:
    return build_host_proposal(
        role=role,
        host_id=host,
        revision=REVISION,
        window_started_at=START,
        generated_at=NOW,
        runtime=runtime(seed),
        attestation_absent=True,
        window_policy=window_policy(),
        staging_health=(staging_health() if role == "VPS_NON_CANONICAL" else None),
        staging_health_sha256=(HEALTH_HASH if role == "VPS_NON_CANONICAL" else None),
    )


def evaluate(local=None, vps=None, policy=None, now=NOW) -> dict:
    return evaluate_pair_plan(
        local=local or proposal("LOCAL_CANONICAL", "local", 10),
        vps=vps or proposal("VPS_NON_CANONICAL", "vps", 20),
        policy=policy or pair_policy(),
        generated_at=now,
    )


def test_matching_distinct_hosts_reach_review_only() -> None:
    result = evaluate()
    assert result["status"] == "READY_FOR_START_ATTESTATION_REVIEW"
    assert result["authority"]["start_attestations_authorized"] is False
    assert len(result["pair_plan_sha256"]) == 64


def test_ready_plan_validates_each_exact_host() -> None:
    result = evaluate()
    validate_pair_plan_for_host(
        result, role="LOCAL_CANONICAL", host_id="local",
        revision=REVISION, window_started_at=START,
    )
    validate_pair_plan_for_host(
        result, role="VPS_NON_CANONICAL", host_id="vps",
        revision=REVISION, window_started_at=START,
    )


@pytest.mark.parametrize(
    ("mutation", "status"),
    [
        ("same_host", "HOST_IDENTITY_CONFLICT"),
        ("revision", "SOFTWARE_MISMATCH"),
        ("window", "WINDOW_MISMATCH"),
        ("stale", "PROPOSAL_STALE"),
        ("tamper", "PROPOSAL_INVALID"),
    ],
)
def test_pair_mismatch_is_attributed(mutation: str, status: str) -> None:
    local = proposal("LOCAL_CANONICAL", "local", 10)
    vps = proposal("VPS_NON_CANONICAL", "vps", 20)
    now = NOW
    if mutation == "same_host":
        vps = proposal("VPS_NON_CANONICAL", "local", 20)
    elif mutation == "revision":
        vps = build_host_proposal(
            role="VPS_NON_CANONICAL", host_id="vps", revision="b" * 40,
            window_started_at=START, generated_at=NOW, runtime=runtime(20),
            attestation_absent=True, window_policy=window_policy(),
            staging_health=staging_health("b" * 40),
            staging_health_sha256=HEALTH_HASH,
        )
    elif mutation == "window":
        later = START + timedelta(hours=1)
        later_now = later - timedelta(minutes=5)
        changed_runtime = runtime(20)
        changed_runtime["heartbeat_generated_at"] = {
            "shadow": (later_now - timedelta(seconds=5)).isoformat(),
            "derivatives": (later_now - timedelta(seconds=5)).isoformat(),
        }
        vps = build_host_proposal(
            role="VPS_NON_CANONICAL", host_id="vps", revision=REVISION,
            window_started_at=later, generated_at=later_now,
            runtime=changed_runtime, attestation_absent=True,
            window_policy=window_policy(),
            staging_health=staging_health(generated_at=later_now),
            staging_health_sha256=HEALTH_HASH,
        )
        now = later_now
    elif mutation == "stale":
        now = NOW + timedelta(minutes=3)
    else:
        vps["host_id"] = "tampered"
    assert evaluate(local, vps, now=now)["status"] == status


def test_existing_attestation_blocks_host_proposal() -> None:
    with pytest.raises(ValueError, match="existing attestation"):
        build_host_proposal(
            role="LOCAL_CANONICAL", host_id="local", revision=REVISION,
            window_started_at=START, generated_at=NOW, runtime=runtime(10),
            attestation_absent=False, window_policy=window_policy(),
        )


def test_pair_policy_authority_expansion_has_priority() -> None:
    unsafe = pair_policy()
    unsafe["start_attestations_authorized"] = True
    with pytest.raises(ValueError, match="start_attestations_authorized"):
        evaluate(policy=unsafe)


@pytest.mark.parametrize("field", ("host_id", "revision", "window", "hash"))
def test_host_validation_rejects_plan_drift(field: str) -> None:
    result = evaluate()
    kwargs = {
        "role": "LOCAL_CANONICAL", "host_id": "local",
        "revision": REVISION, "window_started_at": START,
    }
    if field == "host_id":
        kwargs["host_id"] = "other"
    elif field == "revision":
        kwargs["revision"] = "b" * 40
    elif field == "window":
        kwargs["window_started_at"] = START + timedelta(hours=1)
    else:
        result["pair_plan_sha256"] = "0" * 64
    with pytest.raises(ValueError):
        validate_pair_plan_for_host(result, **kwargs)


def test_proposal_is_replaceable_but_grants_no_start_authority() -> None:
    value = proposal("LOCAL_CANONICAL", "local")
    assert value["readiness"]["attestation_absent"] is True
    assert value["authority"]["start_attestations_authorized"] is False
    assert value["authority"]["real_orders"] is False


def test_vps_proposal_requires_fresh_revision_bound_post_activation_health() -> None:
    missing = build_host_proposal(
        role="VPS_NON_CANONICAL", host_id="vps", revision=REVISION,
        window_started_at=START, generated_at=NOW, runtime=runtime(20),
        attestation_absent=True, window_policy=window_policy(),
    )
    assert missing["readiness"]["post_activation_health_safe"] is False
    assert evaluate(vps=missing)["status"] == "PROPOSAL_INVALID"

    stale_health = staging_health(generated_at=NOW - timedelta(minutes=6))
    stale = build_host_proposal(
        role="VPS_NON_CANONICAL", host_id="vps", revision=REVISION,
        window_started_at=START, generated_at=NOW, runtime=runtime(20),
        attestation_absent=True, window_policy=window_policy(),
        staging_health=stale_health, staging_health_sha256=HEALTH_HASH,
    )
    assert stale["readiness"]["post_activation_health_safe"] is False


def test_pair_plan_preserves_vps_health_hash_for_start_review() -> None:
    result = evaluate()
    projected = result["hosts"]["VPS_NON_CANONICAL"]["staging_health"]
    assert projected["required"] is True
    assert projected["safe"] is True
    assert projected["sha256"] == HEALTH_HASH


def test_pair_revalidates_projected_health_age_instead_of_trusting_safe_flag() -> None:
    value = proposal("VPS_NON_CANONICAL", "vps", 20)
    value["staging_health"]["age_seconds"] = 301
    payload = dict(value)
    payload.pop("proposal_sha256")
    import json
    value["proposal_sha256"] = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    assert evaluate(vps=value)["status"] == "PROPOSAL_INVALID"
