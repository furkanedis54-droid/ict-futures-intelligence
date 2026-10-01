"""Run the read-only Ubuntu VPS staging admission audit."""

from __future__ import annotations

import argparse
import ctypes
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data.vps_host_admission import evaluate_vps_host_admission


DEFAULT_CONFIG = ROOT / "configs/operations/vps_host_admission_v1.json"


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    # The pure evaluator owns the complete contract validation.
    evaluate_vps_host_admission(
        host={},
        software={"missing_required_paths": []},
        authority_flags=_authority_flags(payload),
        policy=payload,
        generated_at=datetime.now(timezone.utc),
    )
    return payload


def build_report(config: dict[str, Any]) -> dict[str, Any]:
    total_memory, available_memory = _memory_status()
    os_release = _os_release()
    software = _software_state(config)
    host = {
        "os_id": os_release.get("ID", "").lower(),
        "os_version": os_release.get("VERSION_ID", ""),
        "architecture": platform.machine().lower(),
        "timezone": _timedatectl("Timezone"),
        "ntp_synchronized": _timedatectl("NTPSynchronized") == "yes",
        "logical_cpu_count": os.cpu_count() or 0,
        "total_memory_bytes": total_memory,
        "available_memory_bytes": available_memory,
        "disk_free_bytes": shutil.disk_usage(ROOT).free,
    }
    return evaluate_vps_host_admission(
        host=host,
        software=software,
        authority_flags=_authority_flags(config),
        policy=config,
        generated_at=datetime.now(timezone.utc),
    )


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def _authority_flags(config: dict[str, Any]) -> dict[str, bool]:
    return {
        field: config.get(field)
        for field in (
            "installation_authorized",
            "service_start_authorized",
            "data_migration_authorized",
            "strategy_decisions_changed",
            "paper_orders",
            "real_orders",
        )
    }


def _software_state(config: dict[str, Any]) -> dict[str, Any]:
    required = [ROOT / value for value in config["required_paths"]]
    branch = _git("rev-parse", "--abbrev-ref", "HEAD")
    head = _git("rev-parse", "HEAD")
    origin_head = _git("rev-parse", "origin/main")
    return {
        "python_version": list(sys.version_info[:3]),
        "branch": branch,
        "head": head,
        "origin_head": origin_head,
        "head_matches_origin": bool(head) and head == origin_head,
        "worktree_clean": _git("status", "--porcelain") == "",
        "missing_required_paths": [
            str(path.relative_to(ROOT)) for path in required if not path.exists()
        ],
    }


def _git(*arguments: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *arguments], cwd=ROOT, check=True, capture_output=True, text=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def _os_release() -> dict[str, str]:
    path = Path("/etc/os-release")
    if not path.exists():
        return {"ID": platform.system(), "VERSION_ID": platform.release()}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if "=" not in line or line.startswith("#"):
            continue
        key, value = line.split("=", 1)
        values[key] = value.strip().strip('"')
    return values


def _timedatectl(property_name: str) -> str | None:
    try:
        result = subprocess.run(
            ["timedatectl", "show", f"--property={property_name}", "--value"],
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip()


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args(argv)
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    config = load_config(config_path)
    report = build_report(config)
    output = Path(config["output_path"])
    if not output.is_absolute():
        output = ROOT / output
    write_report(output, report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "READY_FOR_STAGING_INSTALL_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
