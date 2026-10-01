"""Pure evaluation for the microstructure pilot host-capacity preflight."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any


class HostPreflightStatus(StrEnum):
    READY_FOR_CANARY_IMPLEMENTATION_REVIEW = (
        "READY_FOR_CANARY_IMPLEMENTATION_REVIEW"
    )
    CAPACITY_PASS_START_DEFERRED = "CAPACITY_PASS_START_DEFERRED"
    INSUFFICIENT_HOST_CAPACITY = "INSUFFICIENT_HOST_CAPACITY"
    RUNTIME_UNSAFE = "RUNTIME_UNSAFE"


def evaluate_host_preflight(
    *,
    host: Mapping[str, int],
    runtime: Mapping[str, Any],
    pilot_resources: Mapping[str, int],
    minimum_logical_cpu_count: int,
    minimum_total_memory_bytes: int,
    minimum_available_memory_bytes: int,
    other_runtime_disk_reserve_bytes: int,
    generated_at: datetime,
) -> dict[str, Any]:
    """Evaluate capacity separately from current-runtime deferral conditions."""
    _utc(generated_at)
    _positive_ints(
        host,
        ("logical_cpu_count", "total_memory_bytes", "available_memory_bytes", "disk_free_bytes"),
        label="host",
    )
    _positive_ints(
        pilot_resources,
        (
            "pilot_storage_bytes_maximum",
            "minimum_free_disk_bytes",
            "process_rss_bytes_maximum",
        ),
        label="pilot_resources",
    )
    for value in (
        minimum_logical_cpu_count,
        minimum_total_memory_bytes,
        minimum_available_memory_bytes,
        other_runtime_disk_reserve_bytes,
    ):
        if not isinstance(value, int) or value <= 0:
            raise ValueError("preflight requirements must be positive integers")

    existing_30d = runtime.get("existing_projected_growth_bytes_30d")
    if not isinstance(existing_30d, int) or existing_30d < 0:
        raise ValueError("existing 30-day growth projection must be non-negative")
    required_free = (
        pilot_resources["minimum_free_disk_bytes"]
        + pilot_resources["pilot_storage_bytes_maximum"]
        + existing_30d
        + other_runtime_disk_reserve_bytes
    )
    capacity_checks = {
        "logical_cpu": host["logical_cpu_count"] >= minimum_logical_cpu_count,
        "total_memory": host["total_memory_bytes"] >= minimum_total_memory_bytes,
        "available_memory": (
            host["available_memory_bytes"] >= minimum_available_memory_bytes
            and host["available_memory_bytes"]
            >= pilot_resources["process_rss_bytes_maximum"]
        ),
        "disk_reservation": host["disk_free_bytes"] >= required_free,
    }
    capacity_safe = all(capacity_checks.values())

    runtime_checks = {
        "shadow_collector_running": runtime.get("shadow_collector_running") is True,
        "shadow_panel_fresh": runtime.get("shadow_panel_status") == "FRESH",
        "derivatives_child_running": runtime.get("derivatives_child_running") is True,
        "derivatives_sidecar_fresh": (
            runtime.get("derivatives_sidecar_status") == "FRESH"
        ),
        "real_orders_disabled": runtime.get("real_orders_enabled") is False,
    }
    runtime_safe = all(runtime_checks.values())
    deferral_reasons: list[str] = []
    if runtime.get("shadow_strategy_startup_grace") is True:
        deferral_reasons.append("SHADOW_STRATEGY_STARTUP_RECOVERY")
    missing_panels = runtime.get("derivatives_missing_panel_count")
    if not isinstance(missing_panels, int) or missing_panels < 0:
        raise ValueError("derivatives missing-panel count must be non-negative")
    if missing_panels:
        deferral_reasons.append("DERIVATIVES_HISTORICAL_BACKFILL_ACTIVE")

    if not capacity_safe:
        status = HostPreflightStatus.INSUFFICIENT_HOST_CAPACITY
    elif not runtime_safe:
        status = HostPreflightStatus.RUNTIME_UNSAFE
    elif deferral_reasons:
        status = HostPreflightStatus.CAPACITY_PASS_START_DEFERRED
    else:
        status = HostPreflightStatus.READY_FOR_CANARY_IMPLEMENTATION_REVIEW
    return {
        "schema_version": 1,
        "policy_version": "microstructure-host-preflight-v1",
        "generated_at": generated_at.isoformat(),
        "status": status.value,
        "host": dict(host),
        "capacity": {
            "safe": capacity_safe,
            "checks": capacity_checks,
            "required_free_disk_bytes": required_free,
            "free_disk_margin_bytes": host["disk_free_bytes"] - required_free,
            "existing_projected_growth_bytes_30d": existing_30d,
        },
        "runtime": {
            "safe": runtime_safe,
            "checks": runtime_checks,
            "deferral_reasons": deferral_reasons,
            "derivatives_missing_panel_count": missing_panels,
        },
        "authority": {
            "mode": "READ_ONLY_HOST_CAPACITY_AUDIT",
            "source_live_probe_performed": False,
            "collector_implementation_authorized": False,
            "data_collection_authorized": False,
            "runtime_changed": False,
            "strategy_decisions_changed": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def _positive_ints(
    values: Mapping[str, Any], fields: tuple[str, ...], *, label: str,
) -> None:
    for field in fields:
        value = values.get(field)
        if not isinstance(value, int) or value <= 0:
            raise ValueError(f"{label}.{field} must be a positive integer")


def _utc(value: datetime) -> None:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("generated_at must use UTC")
