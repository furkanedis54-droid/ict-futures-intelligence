from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib

import pytest

from data.vps_staging_post_activation_health import evaluate_post_activation_health


UTC = timezone.utc
NOW = datetime(2026, 10, 2, 18, 0, tzinfo=UTC)
REVISION = "a" * 40
POST_HASH = hashlib.sha256(b"post").hexdigest()
REVIEW_HASH = hashlib.sha256(b"review").hexdigest()
SERVICES = [
    "ict-derivatives-sidecar.service",
    "ict-forward-shadow.service",
    "ict-derivative-observability.timer",
]


def policy() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-post-activation-health-v1",
        "authority": "READ_ONLY_POST_ACTIVATION_HEALTH",
        "required_post_install_status": "INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW",
        "required_activation_review_status": "READY_FOR_EXPLICIT_ACTIVATION_REVIEW",
        "maximum_input_age_seconds": 3600,
        "maximum_future_skew_seconds": 60,
        "heartbeat_maximum_age_seconds": 180,
        "services": SERVICES,
        "commands_executed": False,
        "staging_window_authorized": False,
        "canonical_role_change_authorized": False,
        "local_service_stop_authorized": False,
        "data_migration_authorized": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def post_install() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-installation-attestation-v1",
        "generated_at": (NOW - timedelta(minutes=10)).isoformat(),
        "status": "INSTALLATION_VERIFIED_FOR_ACTIVATION_REVIEW",
        "installation_completed": True,
        "software_revision": REVISION,
        "authority": {
            "safe": True,
            "service_activation_authorized": False,
            "canonical_role_change_authorized": False,
            "local_service_stop_authorized": False,
            "data_migration_authorized": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def activation_review() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-service-activation-review-v1",
        "generated_at": (NOW - timedelta(minutes=5)).isoformat(),
        "status": "READY_FOR_EXPLICIT_ACTIVATION_REVIEW",
        "installation_attestation": {"sha256": POST_HASH},
        "software": {"current_revision": REVISION},
        "authority": {
            "safe": True,
            "commands_executed": False,
            "service_activation_authorized": False,
            "canonical_role_change_authorized": False,
            "local_service_stop_authorized": False,
            "data_migration_authorized": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def shadow() -> dict:
    return {
        "generated_at": (NOW - timedelta(seconds=30)).isoformat(),
        "panel_health": {"status": "FRESH"},
        "strategy_pipeline_health": {"status": "FRESH"},
        "real_order_submission": False,
        "telegram_mutation": False,
    }


def derivatives() -> dict:
    return {
        "generated_at": (NOW - timedelta(seconds=20)).isoformat(),
        "sidecar_health": {"status": "FRESH"},
        "real_order_submission": False,
        "telegram_mutation": False,
    }


def build(**overrides) -> dict:
    arguments = {
        "post_install": post_install(),
        "post_install_sha256": POST_HASH,
        "activation_review": activation_review(),
        "activation_review_sha256": REVIEW_HASH,
        "current_revision": REVISION,
        "platform_evidence": {"system": "Linux", "systemctl_available": True},
        "service_states": [
            {"unit": unit, "active": True, "enabled": True} for unit in SERVICES
        ],
        "shadow_heartbeat": shadow(),
        "derivatives_heartbeat": derivatives(),
        "database_checks": {"shadow": "ok", "derivatives": "ok"},
        "policy": policy(),
        "generated_at": NOW,
    }
    arguments.update(overrides)
    return evaluate_post_activation_health(**arguments)


def test_ready_health_is_read_only_and_grants_no_window_authority() -> None:
    result = build()
    assert result["status"] == "READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW"
    assert result["authority"]["staging_window_authorized"] is False
    assert result["observations_only"]["mutating_commands_invoked"] is False
    assert result["services"]["safe"] is True
    assert result["runtime"]["safe"] is True
    assert result["databases"]["safe"] is True


@pytest.mark.parametrize(
    ("mutation", "expected"),
    [
        ("platform", "PLATFORM_BLOCKED"),
        ("post", "PREREQUISITE_BLOCKED"),
        ("review_hash", "PREREQUISITE_BLOCKED"),
        ("revision", "SOFTWARE_DRIFT"),
        ("inactive", "SERVICE_HEALTH_BLOCKED"),
        ("stale_shadow", "RUNTIME_HEALTH_BLOCKED"),
        ("strategy", "RUNTIME_HEALTH_BLOCKED"),
        ("orders", "RUNTIME_HEALTH_BLOCKED"),
        ("database", "DATABASE_HEALTH_BLOCKED"),
    ],
)
def test_health_blockers_are_attributed(mutation: str, expected: str) -> None:
    current_post = post_install()
    current_review = activation_review()
    current_platform = {"system": "Linux", "systemctl_available": True}
    states = [{"unit": unit, "active": True, "enabled": True} for unit in SERVICES]
    current_shadow = shadow()
    checks = {"shadow": "ok", "derivatives": "ok"}
    revision = REVISION
    if mutation == "platform":
        current_platform["system"] = "Windows"
    elif mutation == "post":
        current_post["status"] = "PLATFORM_BLOCKED"
    elif mutation == "review_hash":
        current_review["installation_attestation"]["sha256"] = "f" * 64
    elif mutation == "revision":
        revision = "b" * 40
    elif mutation == "inactive":
        states[0]["active"] = False
    elif mutation == "stale_shadow":
        current_shadow["generated_at"] = (NOW - timedelta(seconds=181)).isoformat()
    elif mutation == "strategy":
        current_shadow["strategy_pipeline_health"]["status"] = "STARTUP_GRACE"
    elif mutation == "orders":
        current_shadow["real_order_submission"] = True
    else:
        checks["derivatives"] = "locked"
    result = build(
        post_install=current_post,
        activation_review=current_review,
        current_revision=revision,
        platform_evidence=current_platform,
        service_states=states,
        shadow_heartbeat=current_shadow,
        database_checks=checks,
    )
    assert result["status"] == expected


def test_extra_service_and_authority_expansion_fail_closed() -> None:
    states = [{"unit": unit, "active": True, "enabled": True} for unit in SERVICES]
    states.append({"unit": "extra.service", "active": True, "enabled": True})
    assert build(service_states=states)["status"] == "SERVICE_HEALTH_BLOCKED"
    unsafe = policy()
    unsafe["staging_window_authorized"] = True
    with pytest.raises(ValueError, match="staging_window_authorized"):
        build(policy=unsafe)


def test_malformed_time_fails_closed() -> None:
    current = activation_review()
    current["generated_at"] = "bad"
    assert build(activation_review=current)["status"] == "PREREQUISITE_BLOCKED"
