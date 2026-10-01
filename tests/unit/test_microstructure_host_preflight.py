from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from data.microstructure_host_preflight import evaluate_host_preflight
from scripts.run_microstructure_host_preflight import load_config


NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)
GIB = 1024**3
ROOT = Path(__file__).resolve().parents[2]


def _host() -> dict[str, int]:
    return {
        "logical_cpu_count": 8,
        "total_memory_bytes": 16 * GIB,
        "available_memory_bytes": 8 * GIB,
        "disk_free_bytes": 300 * GIB,
    }


def _runtime() -> dict:
    return {
        "shadow_collector_running": True,
        "shadow_panel_status": "FRESH",
        "shadow_strategy_startup_grace": False,
        "derivatives_child_running": True,
        "derivatives_sidecar_status": "FRESH",
        "derivatives_missing_panel_count": 0,
        "existing_projected_growth_bytes_30d": 3 * GIB,
        "real_orders_enabled": False,
    }


def _resources() -> dict[str, int]:
    return {
        "pilot_storage_bytes_maximum": 20 * GIB,
        "minimum_free_disk_bytes": 100 * GIB,
        "process_rss_bytes_maximum": 2 * GIB,
    }


def _evaluate(host=None, runtime=None):
    return evaluate_host_preflight(
        host=host or _host(),
        runtime=runtime or _runtime(),
        pilot_resources=_resources(),
        minimum_logical_cpu_count=4,
        minimum_total_memory_bytes=8 * GIB,
        minimum_available_memory_bytes=4 * GIB,
        other_runtime_disk_reserve_bytes=10 * GIB,
        generated_at=NOW,
    )


def test_capacity_passes_only_to_implementation_review() -> None:
    report = _evaluate()
    assert report["status"] == "READY_FOR_CANARY_IMPLEMENTATION_REVIEW"
    assert report["capacity"]["safe"] is True
    assert report["runtime"]["safe"] is True
    assert all(value is False for value in report["authority"].values() if isinstance(value, bool))


def test_active_recovery_defers_start_without_calling_runtime_unsafe() -> None:
    runtime = _runtime()
    runtime["shadow_strategy_startup_grace"] = True
    runtime["derivatives_missing_panel_count"] = 219
    report = _evaluate(runtime=runtime)
    assert report["status"] == "CAPACITY_PASS_START_DEFERRED"
    assert report["runtime"]["safe"] is True
    assert report["runtime"]["deferral_reasons"] == [
        "SHADOW_STRATEGY_STARTUP_RECOVERY",
        "DERIVATIVES_HISTORICAL_BACKFILL_ACTIVE",
    ]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("logical_cpu_count", 2),
        ("total_memory_bytes", 4 * GIB),
        ("available_memory_bytes", 1 * GIB),
        ("disk_free_bytes", 100 * GIB),
    ],
)
def test_host_capacity_failure_is_fail_closed(field: str, value: int) -> None:
    host = _host()
    host[field] = value
    report = _evaluate(host=host)
    assert report["status"] == "INSUFFICIENT_HOST_CAPACITY"
    assert report["capacity"]["safe"] is False


def test_stale_collector_or_order_authority_is_runtime_unsafe() -> None:
    runtime = _runtime()
    runtime["derivatives_sidecar_status"] = "STALE"
    runtime["real_orders_enabled"] = True
    report = _evaluate(runtime=runtime)
    assert report["status"] == "RUNTIME_UNSAFE"
    assert report["runtime"]["safe"] is False


def test_invalid_missing_count_and_non_utc_time_are_rejected() -> None:
    runtime = _runtime()
    runtime["derivatives_missing_panel_count"] = -1
    with pytest.raises(ValueError, match="missing-panel"):
        _evaluate(runtime=runtime)
    with pytest.raises(ValueError, match="UTC"):
        evaluate_host_preflight(
            host=_host(), runtime=_runtime(), pilot_resources=_resources(),
            minimum_logical_cpu_count=4,
            minimum_total_memory_bytes=8 * GIB,
            minimum_available_memory_bytes=4 * GIB,
            other_runtime_disk_reserve_bytes=10 * GIB,
            generated_at=datetime(2026, 10, 1),
        )


def test_real_runner_config_is_read_only_and_rejects_authority_drift(
    tmp_path: Path,
) -> None:
    config = load_config()
    assert config["source_live_probe_authorized"] is False
    assert config["data_collection_authorized"] is False
    config["collector_implementation_authorized"] = True
    path = tmp_path / "unsafe.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="collector_implementation_authorized"):
        load_config(path)
