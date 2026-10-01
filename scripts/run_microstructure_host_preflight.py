"""Run the read-only microstructure pilot host/source preflight."""

from __future__ import annotations

import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from data.microstructure_feasibility_contract import (
    validate_microstructure_pilot_contract,
)
from data.microstructure_host_preflight import evaluate_host_preflight


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs/operations/microstructure_host_preflight_v1.json"


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("unexpected host preflight schema_version")
    if payload.get("policy_version") != "microstructure-host-preflight-v1":
        raise ValueError("unexpected host preflight policy_version")
    if payload.get("authority") != "READ_ONLY_HOST_CAPACITY_AUDIT":
        raise ValueError("host preflight must remain read only")
    for field in (
        "source_live_probe_authorized",
        "collector_implementation_authorized",
        "data_collection_authorized",
        "runtime_changed",
        "strategy_decisions_changed",
        "paper_orders",
        "real_orders",
    ):
        if payload.get(field) is not False:
            raise ValueError(f"{field} must be false")
    return payload


def build_report(config: dict[str, Any]) -> dict[str, Any]:
    pilot_path = _resolve(config["pilot_config_path"])
    raw_pilot = pilot_path.read_bytes()
    if hashlib.sha256(raw_pilot).hexdigest() != config["pilot_config_sha256"]:
        raise ValueError("pilot config hash mismatch")
    pilot = json.loads(raw_pilot)
    validate_microstructure_pilot_contract(pilot)

    shadow = _read_json(config["shadow_heartbeat_path"])
    derivatives = _read_json(config["derivatives_supervisor_heartbeat_path"])
    readiness = _read_json(config["derivatives_readiness_path"])
    total_memory, available_memory = _memory_status()
    disk = shutil.disk_usage(ROOT)
    real_order_values = (
        shadow.get("real_order_submission"),
        derivatives.get("real_order_submission"),
    )
    runtime = {
        "shadow_collector_running": shadow.get("collector_running"),
        "shadow_panel_status": shadow.get("panel_health", {}).get("status"),
        "shadow_strategy_startup_grace": shadow.get(
            "strategy_pipeline_within_startup_grace"
        ),
        "derivatives_child_running": derivatives.get("child_running"),
        "derivatives_sidecar_status": derivatives.get(
            "sidecar_health", {}
        ).get("status"),
        "derivatives_missing_panel_count": readiness.get(
            "continuity", {}
        ).get("missing_or_invalid_panel_count"),
        "existing_projected_growth_bytes_30d": int(
            readiness.get("operations", {}).get(
                "projected_logical_growth_bytes_30d", 0
            )
        ),
        "real_orders_enabled": any(value is not False for value in real_order_values),
    }
    return evaluate_host_preflight(
        host={
            "logical_cpu_count": os.cpu_count() or 0,
            "total_memory_bytes": total_memory,
            "available_memory_bytes": available_memory,
            "disk_free_bytes": disk.free,
        },
        runtime=runtime,
        pilot_resources=pilot["resources"],
        minimum_logical_cpu_count=config["minimum_logical_cpu_count"],
        minimum_total_memory_bytes=config["minimum_total_memory_bytes"],
        minimum_available_memory_bytes=config["minimum_available_memory_bytes"],
        other_runtime_disk_reserve_bytes=config[
            "other_runtime_disk_reserve_bytes"
        ],
        generated_at=datetime.now(timezone.utc),
    )


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def _read_json(value: str) -> dict[str, Any]:
    return json.loads(_resolve(value).read_text(encoding="utf-8"))


def _memory_status() -> tuple[int, int]:
    if os.name == "nt":
        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", ctypes.c_ulong),
                ("memory_load", ctypes.c_ulong),
                ("total_physical", ctypes.c_ulonglong),
                ("available_physical", ctypes.c_ulonglong),
                ("total_page_file", ctypes.c_ulonglong),
                ("available_page_file", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("available_virtual", ctypes.c_ulonglong),
                ("available_extended_virtual", ctypes.c_ulonglong),
            ]
        status = MemoryStatus()
        status.length = ctypes.sizeof(MemoryStatus)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            raise OSError("GlobalMemoryStatusEx failed")
        return int(status.total_physical), int(status.available_physical)
    page_size = os.sysconf("SC_PAGE_SIZE")
    return (
        int(page_size * os.sysconf("SC_PHYS_PAGES")),
        int(page_size * os.sysconf("SC_AVPHYS_PAGES")),
    )


def main() -> int:
    config = load_config()
    report = build_report(config)
    write_report(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
