"""Cross-policy audit for the complete prepared VPS staging chain."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any


_VERSIONS = (
    "vps-staging-install-plan-v1",
    "vps-staging-execution-checklist-v1",
    "vps-staging-post-install-attestation-v1",
    "vps-staging-service-activation-review-v1",
    "vps-staging-post-activation-health-v1",
    "vps-staging-pair-v1",
    "vps-staging-window-v1",
    "vps-staging-evidence-v1",
    "vps-staging-comparison-v1",
)


def evaluate_operational_contracts(
    *, policies: Mapping[str, Mapping[str, Any]], audit_policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Return attributed static-contract checks; perform no host operation."""
    now = _utc(generated_at)
    _validate_audit_policy(audit_policy)
    checks: dict[str, bool] = {}
    checks["exact_policy_set"] = set(policies) == set(_VERSIONS)
    checks["policy_identity"] = all(
        isinstance(policies.get(version), Mapping)
        and policies[version].get("schema_version") == 1
        and policies[version].get("policy_version") == version
        for version in _VERSIONS
    )
    if not checks["exact_policy_set"] or not checks["policy_identity"]:
        return _report(now, checks, audit_policy)

    install = policies[_VERSIONS[0]]
    execution = policies[_VERSIONS[1]]
    post_install = policies[_VERSIONS[2]]
    activation = policies[_VERSIONS[3]]
    post_activation = policies[_VERSIONS[4]]
    pair = policies[_VERSIONS[5]]
    window = policies[_VERSIONS[6]]
    evidence = policies[_VERSIONS[7]]
    comparison = policies[_VERSIONS[8]]

    checks["authority_fail_closed"] = all(
        _authority_false(policy) for policy in policies.values()
    )
    checks["install_to_activation_hash_chain"] = bool(
        install.get("output_path") == execution.get("install_plan_path")
        and execution.get("output_path") == post_install.get("execution_checklist_path")
        and execution.get("output_path") == activation.get("execution_checklist_path")
        and post_install.get("output_path") == activation.get("installation_attestation_path")
        and post_install.get("output_path") == post_activation.get("post_install_attestation_path")
        and activation.get("output_path") == post_activation.get("activation_review_path")
        and post_activation.get("output_path") == pair.get("vps_post_activation_health_path")
    )
    checks["pair_window_evidence_chain"] = bool(
        pair.get("pair_plan_path") == window.get("pair_plan_path")
        and window.get("local_attestation_path") == evidence.get("local_start_attestation_path")
        and window.get("vps_attestation_path") == evidence.get("vps_start_attestation_path")
        and evidence.get("local_output_path") == comparison.get("local_evidence_path")
        and evidence.get("vps_output_path") == comparison.get("vps_evidence_path")
    )

    install_units = {
        item.get("target") for item in install.get("files", [])
        if isinstance(item, Mapping)
    }
    post_units = {
        item.get("target") for item in post_install.get("units", [])
        if isinstance(item, Mapping)
    }
    activation_units = {
        item.get("target") for item in activation.get("installed_units", [])
        if isinstance(item, Mapping)
    }
    activation_order = activation.get("activation_order")
    checks["unit_set_consistent"] = bool(
        len(install_units) == 4
        and install_units == post_units == activation_units
    )
    checks["activation_rollback_order_safe"] = bool(
        activation_order == [
            "ict-derivatives-sidecar.service",
            "ict-forward-shadow.service",
            "ict-derivative-observability.timer",
        ]
        and activation.get("rollback_order") == list(reversed(activation_order))
        and post_activation.get("services") == activation_order
    )
    expected_window = audit_policy["expected_window_seconds"]
    checks["window_duration_consistent"] = all(
        policy.get(field) == expected_window
        for policy, field in (
            (pair, "window_seconds"), (window, "window_seconds"),
            (evidence, "window_seconds"), (comparison, "minimum_window_seconds"),
        )
    )
    htf_interval = evidence.get("htf_interval_seconds")
    derivative_interval = evidence.get("derivatives_interval_seconds")
    checks["panel_math_consistent"] = bool(
        isinstance(htf_interval, int) and htf_interval > 0
        and isinstance(derivative_interval, int) and derivative_interval > 0
        and expected_window // htf_interval == audit_policy["expected_htf_panels"]
        == comparison.get("required_htf_live_panels")
        and expected_window // derivative_interval
        == audit_policy["expected_derivative_panels"]
        == comparison.get("required_derivative_live_panels")
    )
    checks["universe_consistent"] = bool(
        evidence.get("expected_htf_symbol_count")
        == comparison.get("expected_htf_symbol_count") == 100
        and evidence.get("expected_derivative_eligible_count")
        == comparison.get("expected_derivative_eligible_count") == 99
    )
    checks["database_paths_consistent"] = bool(
        post_activation.get("shadow_database_path") == evidence.get("htf_database_path")
        and post_activation.get("derivatives_database_path")
        == evidence.get("derivatives_database_path")
    )
    checks["vps_health_required_before_pairing"] = bool(
        isinstance(pair.get("maximum_vps_health_age_seconds"), int)
        and 0 < pair["maximum_vps_health_age_seconds"] <= 300
        and pair.get("vps_post_activation_health_path")
        == post_activation.get("output_path")
    )
    checks["rollback_preserves_data_boundary"] = bool(
        activation.get("data_migration_authorized") is False
        and activation.get("canonical_role_change_authorized") is False
        and comparison.get("data_migration_authorized") is False
        and comparison.get("cutover_authorized") is False
    )
    return _report(now, checks, audit_policy)


def _authority_false(policy: Mapping[str, Any]) -> bool:
    dangerous = (
        "installation_authorized", "commands_executed", "daemon_reload_performed",
        "service_enable_authorized", "service_start_authorized",
        "service_activation_authorized", "staging_window_authorized",
        "start_attestations_authorized", "cutover_authorized",
        "canonical_role_changed", "canonical_role_change_authorized",
        "service_stop_authorized", "local_service_stop_authorized",
        "data_migration_authorized", "strategy_decisions_changed",
        "paper_orders", "real_orders",
    )
    return all(policy.get(field) is not True for field in dangerous)


def _report(
    now: datetime, checks: Mapping[str, bool], audit_policy: Mapping[str, Any]
) -> dict[str, Any]:
    blockers = [name for name, passed in checks.items() if not passed]
    safe = not blockers and len(checks) == 13
    return {
        "schema_version": 1,
        "policy_version": "vps-operational-contract-audit-v1",
        "generated_at": now.isoformat(),
        "status": "PASS" if safe else "FAIL",
        "checks": dict(checks),
        "blockers": blockers,
        "authority": {
            "safe": all(audit_policy.get(field) is False for field in (
                "changes_runtime", "canonical_role_change_authorized",
                "service_mutation_authorized", "data_migration_authorized",
                "strategy_decisions_changed", "paper_orders", "real_orders",
            )),
            "changes_runtime": False,
            "canonical_role_change_authorized": False,
            "service_mutation_authorized": False,
            "data_migration_authorized": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def _validate_audit_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1 or policy.get("policy_version") != "vps-operational-contract-audit-v1":
        raise ValueError("unexpected audit policy")
    if policy.get("authority") != "READ_ONLY_CONTRACT_AUDIT":
        raise ValueError("audit must remain read only")
    if policy.get("expected_window_seconds") != 172800:
        raise ValueError("staging window must remain 48 hours")
    if policy.get("expected_htf_panels") != 48 or policy.get("expected_derivative_panels") != 576:
        raise ValueError("expected panel counts changed")
    for field in (
        "changes_runtime", "canonical_role_change_authorized",
        "service_mutation_authorized", "data_migration_authorized",
        "strategy_decisions_changed", "paper_orders", "real_orders",
    ):
        if policy.get(field) is not False:
            raise ValueError(f"{field} must remain false")


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("generated_at must use UTC")
    return value
