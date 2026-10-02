"""Pure paired-host readiness planning before immutable staging starts."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from enum import StrEnum
import hashlib
import json
import re
from typing import Any

from data.vps_staging_window import create_start_attestation


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_ROLES = frozenset({"LOCAL_CANONICAL", "VPS_NON_CANONICAL"})


class PairStatus(StrEnum):
    READY_FOR_START_ATTESTATION_REVIEW = "READY_FOR_START_ATTESTATION_REVIEW"
    AUTHORITY_UNSAFE = "AUTHORITY_UNSAFE"
    PROPOSAL_INVALID = "PROPOSAL_INVALID"
    HOST_IDENTITY_CONFLICT = "HOST_IDENTITY_CONFLICT"
    SOFTWARE_MISMATCH = "SOFTWARE_MISMATCH"
    WINDOW_MISMATCH = "WINDOW_MISMATCH"
    PROPOSAL_STALE = "PROPOSAL_STALE"


def build_host_proposal(
    *,
    role: str,
    host_id: str,
    revision: str,
    window_started_at: datetime,
    generated_at: datetime,
    runtime: Mapping[str, Any],
    attestation_absent: bool,
    window_policy: Mapping[str, Any],
    staging_health: Mapping[str, Any] | None = None,
    staging_health_sha256: str | None = None,
    maximum_staging_health_age_seconds: int = 300,
) -> dict[str, Any]:
    """Build a replaceable prestart proposal without writing an attestation."""
    if attestation_absent is not True:
        raise ValueError("existing attestation blocks a new proposal")
    prospective = create_start_attestation(
        role=role,
        host_id=host_id,
        revision=revision,
        window_started_at=window_started_at,
        generated_at=generated_at,
        runtime=runtime,
        policy=window_policy,
    )
    health = _staging_health_projection(
        role=role,
        revision=revision,
        generated_at=generated_at,
        staging_health=staging_health,
        staging_health_sha256=staging_health_sha256,
        maximum_age_seconds=maximum_staging_health_age_seconds,
    )
    proposal = {
        "schema_version": 1,
        "policy_version": "vps-staging-host-proposal-v1",
        "generated_at": prospective["generated_at"],
        "role": role,
        "host_id": host_id,
        "code": prospective["code"],
        "window": prospective["window"],
        "runtime_baseline_sha256": _digest(prospective["baseline"]),
        "staging_health": health,
        "readiness": {
            "runtime_safe": True,
            "attestation_absent": True,
            "git_clean_main_origin_equal": True,
            "post_activation_health_safe": health["safe"],
        },
        "authority": {
            "observation_only": True,
            "start_attestations_authorized": False,
            "service_start_authorized": False,
            "canonical_role_changed": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }
    proposal["proposal_sha256"] = _digest(proposal)
    return proposal


def evaluate_pair_plan(
    *,
    local: Mapping[str, Any],
    vps: Mapping[str, Any],
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    _validate_policy(policy)
    now = _utc(generated_at)
    authority_safe = all(
        policy.get(field) is expected
        for field, expected in (
            ("observation_only", True),
            ("start_attestations_authorized", False),
            ("service_start_authorized", False),
            ("canonical_role_changed", False),
            ("strategy_decisions_changed", False),
            ("paper_orders", False),
            ("real_orders", False),
        )
    )
    local_valid = _valid_proposal(
        local, "LOCAL_CANONICAL", policy["maximum_vps_health_age_seconds"]
    )
    vps_valid = _valid_proposal(
        vps, "VPS_NON_CANONICAL", policy["maximum_vps_health_age_seconds"]
    )
    proposals_valid = local_valid and vps_valid
    distinct_hosts = bool(
        proposals_valid and local.get("host_id") != vps.get("host_id")
    )
    same_revision = bool(
        proposals_valid
        and _nested(local, "code", "revision") == _nested(vps, "code", "revision")
    )
    same_window = bool(
        proposals_valid and local.get("window") == vps.get("window")
    )
    window_safe = False
    if same_window:
        started = _parse_utc(_nested(local, "window", "started_at"))
        ended = _parse_utc(_nested(local, "window", "ended_at"))
        window_safe = bool(
            (ended - started).total_seconds() == policy["window_seconds"]
            and now <= started
        )
    ages = []
    if proposals_valid:
        ages = [
            (now - _parse_utc(local["generated_at"])).total_seconds(),
            (now - _parse_utc(vps["generated_at"])).total_seconds(),
        ]
    proposals_fresh = bool(
        ages and all(0 <= age <= policy["maximum_proposal_age_seconds"] for age in ages)
    )
    if not authority_safe:
        status = PairStatus.AUTHORITY_UNSAFE
    elif not proposals_valid:
        status = PairStatus.PROPOSAL_INVALID
    elif not distinct_hosts:
        status = PairStatus.HOST_IDENTITY_CONFLICT
    elif not same_revision:
        status = PairStatus.SOFTWARE_MISMATCH
    elif not same_window or not window_safe:
        status = PairStatus.WINDOW_MISMATCH
    elif not proposals_fresh:
        status = PairStatus.PROPOSAL_STALE
    else:
        status = PairStatus.READY_FOR_START_ATTESTATION_REVIEW
    report = {
        "schema_version": 1,
        "policy_version": "vps-staging-pair-v1",
        "generated_at": now.isoformat(),
        "status": status.value,
        "checks": {
            "authority_safe": authority_safe,
            "local_proposal_valid": local_valid,
            "vps_proposal_valid": vps_valid,
            "distinct_hosts": distinct_hosts,
            "same_revision": same_revision,
            "same_window": same_window,
            "window_safe": window_safe,
            "proposals_fresh": proposals_fresh,
        },
        "hosts": {
            "LOCAL_CANONICAL": _host_projection(local),
            "VPS_NON_CANONICAL": _host_projection(vps),
        },
        "window": local.get("window") if same_window else None,
        "revision": _nested(local, "code", "revision") if same_revision else None,
        "authority": {
            "observation_only": True,
            "start_attestations_authorized": False,
            "service_start_authorized": False,
            "canonical_role_changed": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }
    report["pair_plan_sha256"] = _digest(report)
    return report


def validate_pair_plan_for_host(
    plan: Mapping[str, Any], *, role: str, host_id: str, revision: str,
    window_started_at: datetime,
) -> None:
    payload = dict(plan)
    claimed = payload.pop("pair_plan_sha256", None)
    if not isinstance(claimed, str) or claimed != _digest(payload):
        raise ValueError("pair plan hash mismatch")
    if payload.get("status") != PairStatus.READY_FOR_START_ATTESTATION_REVIEW:
        raise ValueError("pair plan is not ready for start attestation review")
    if role not in _ROLES:
        raise ValueError("invalid staging role")
    host = _nested(payload, "hosts", role)
    if not isinstance(host, Mapping) or host.get("host_id") != host_id:
        raise ValueError("pair plan host identity mismatch")
    if payload.get("revision") != revision:
        raise ValueError("pair plan revision mismatch")
    if _nested(payload, "window", "started_at") != _utc(window_started_at).isoformat():
        raise ValueError("pair plan window mismatch")
    authority = payload.get("authority", {})
    if not (
        authority.get("observation_only") is True
        and authority.get("start_attestations_authorized") is False
        and authority.get("service_start_authorized") is False
        and authority.get("canonical_role_changed") is False
        and authority.get("strategy_decisions_changed") is False
        and authority.get("paper_orders") is False
        and authority.get("real_orders") is False
    ):
        raise ValueError("pair plan authority is unsafe")


def _valid_proposal(
    value: Mapping[str, Any], role: str, maximum_health_age_seconds: int
) -> bool:
    try:
        payload = dict(value)
        claimed = payload.pop("proposal_sha256")
        authority = payload.get("authority", {})
        return bool(
            payload.get("schema_version") == 1
            and payload.get("policy_version") == "vps-staging-host-proposal-v1"
            and payload.get("role") == role
            and isinstance(payload.get("host_id"), str)
            and bool(payload.get("host_id"))
            and isinstance(claimed, str)
            and claimed == _digest(payload)
            and isinstance(_nested(payload, "code", "revision"), str)
            and _REVISION.fullmatch(_nested(payload, "code", "revision")) is not None
            and isinstance(payload.get("runtime_baseline_sha256"), str)
            and _SHA256.fullmatch(payload["runtime_baseline_sha256"]) is not None
            and _valid_staging_health_projection(
                payload.get("staging_health"), role, maximum_health_age_seconds
            )
            and set(payload.get("readiness", {})) == {
                "runtime_safe", "attestation_absent",
                "git_clean_main_origin_equal", "post_activation_health_safe",
            }
            and all(payload["readiness"].values())
            and authority.get("observation_only") is True
            and all(authority.get(field) is False for field in (
                "start_attestations_authorized", "service_start_authorized",
                "canonical_role_changed", "strategy_decisions_changed",
                "paper_orders", "real_orders",
            ))
            and _parse_utc(payload["generated_at"])
            and _parse_utc(payload["window"]["started_at"])
            and _parse_utc(payload["window"]["ended_at"])
        )
    except (KeyError, TypeError, ValueError):
        return False


def _host_projection(value: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "host_id": value.get("host_id"),
        "proposal_sha256": value.get("proposal_sha256"),
        "runtime_baseline_sha256": value.get("runtime_baseline_sha256"),
        "staging_health": value.get("staging_health"),
    }


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1 or policy.get("policy_version") != "vps-staging-pair-v1":
        raise ValueError("unexpected pair policy")
    if policy.get("authority") != "READ_ONLY_STAGING_PAIR_PLAN":
        raise ValueError("pair authority must remain read only")
    for field in (
        "window_seconds", "maximum_proposal_age_seconds",
        "maximum_vps_health_age_seconds",
    ):
        if not isinstance(policy.get(field), int) or isinstance(policy[field], bool) or policy[field] <= 0:
            raise ValueError(f"{field} must be positive")
    health_path = policy.get("vps_post_activation_health_path")
    if not isinstance(health_path, str) or not health_path.startswith("artifacts/vps/"):
        raise ValueError("vps_post_activation_health_path must stay under artifacts/vps")
    if policy.get("observation_only") is not True:
        raise ValueError("observation_only must remain true")
    for field in (
        "start_attestations_authorized", "service_start_authorized",
        "canonical_role_changed", "strategy_decisions_changed", "paper_orders",
        "real_orders",
    ):
        if policy.get(field) is not False:
            raise ValueError(f"{field} must remain false")


def _nested(value: Mapping[str, Any], *keys: str) -> Any:
    current: Any = value
    for key in keys:
        if not isinstance(current, Mapping):
            return None
        current = current.get(key)
    return current


def _staging_health_projection(
    *,
    role: str,
    revision: str,
    generated_at: datetime,
    staging_health: Mapping[str, Any] | None,
    staging_health_sha256: str | None,
    maximum_age_seconds: int,
) -> dict[str, Any]:
    if role == "LOCAL_CANONICAL":
        return {
            "required": False,
            "safe": True,
            "status": "NOT_REQUIRED_FOR_LOCAL_CANONICAL",
            "sha256": None,
            "age_seconds": None,
        }
    value = staging_health if isinstance(staging_health, Mapping) else {}
    age: float | None = None
    try:
        age = (_utc(generated_at) - _parse_utc(value.get("generated_at"))).total_seconds()
    except (TypeError, ValueError):
        pass
    authority = value.get("authority", {})
    safe = bool(
        isinstance(maximum_age_seconds, int)
        and not isinstance(maximum_age_seconds, bool)
        and maximum_age_seconds > 0
        and value.get("schema_version") == 1
        and value.get("policy_version") == "vps-staging-post-activation-health-v1"
        and value.get("status") == "READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW"
        and _nested(value, "software", "current_revision") == revision
        and isinstance(staging_health_sha256, str)
        and _SHA256.fullmatch(staging_health_sha256) is not None
        and age is not None
        and 0 <= age <= maximum_age_seconds
        and isinstance(authority, Mapping)
        and authority.get("safe") is True
        and all(authority.get(field) is False for field in (
            "commands_executed", "staging_window_authorized",
            "canonical_role_change_authorized", "local_service_stop_authorized",
            "data_migration_authorized", "strategy_decisions_changed",
            "paper_orders", "real_orders",
        ))
    )
    return {
        "required": True,
        "safe": safe,
        "status": value.get("status"),
        "sha256": staging_health_sha256,
        "age_seconds": age,
    }


def _valid_staging_health_projection(
    value: Any, role: str, maximum_age_seconds: int
) -> bool:
    if not isinstance(value, Mapping):
        return False
    if role == "LOCAL_CANONICAL":
        return bool(
            value.get("required") is False
            and value.get("safe") is True
            and value.get("status") == "NOT_REQUIRED_FOR_LOCAL_CANONICAL"
            and value.get("sha256") is None
            and value.get("age_seconds") is None
        )
    return bool(
        value.get("required") is True
        and value.get("safe") is True
        and value.get("status") == "READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW"
        and isinstance(value.get("sha256"), str)
        and _SHA256.fullmatch(value["sha256"]) is not None
        and isinstance(value.get("age_seconds"), (int, float))
        and not isinstance(value.get("age_seconds"), bool)
        and 0 <= value["age_seconds"] <= maximum_age_seconds
    )


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _parse_utc(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    return _utc(datetime.fromisoformat(value.replace("Z", "+00:00")))


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("timestamp must use UTC")
    return value
