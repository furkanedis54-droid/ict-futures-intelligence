from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from data.vps_host_admission import evaluate_vps_host_admission
from scripts.run_vps_host_admission import load_config


ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 10, 2, tzinfo=timezone.utc)
GIB = 1024**3


def _policy() -> dict:
    return load_config()


def _host() -> dict:
    return {
        "os_id": "ubuntu",
        "os_version": "24.04",
        "architecture": "x86_64",
        "timezone": "Etc/UTC",
        "ntp_synchronized": True,
        "logical_cpu_count": 4,
        "total_memory_bytes": 8 * GIB,
        "available_memory_bytes": 6 * GIB,
        "disk_free_bytes": 180 * GIB,
    }


def _software() -> dict:
    return {
        "python_version": [3, 12, 3],
        "branch": "main",
        "head": "a" * 40,
        "origin_head": "a" * 40,
        "head_matches_origin": True,
        "worktree_clean": True,
        "missing_required_paths": [],
    }


def _authority() -> dict[str, bool]:
    return {
        "installation_authorized": False,
        "service_start_authorized": False,
        "data_migration_authorized": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def _evaluate(*, host=None, software=None, authority=None, policy=None):
    return evaluate_vps_host_admission(
        host=host or _host(),
        software=software or _software(),
        authority_flags=authority or _authority(),
        policy=policy or _policy(),
        generated_at=NOW,
    )


def test_ready_is_review_only_and_never_authorizes_install_or_orders() -> None:
    report = _evaluate()
    assert report["status"] == "READY_FOR_STAGING_INSTALL_REVIEW"
    assert report["platform"]["safe"] is True
    assert report["capacity"]["safe"] is True
    assert report["software"]["safe"] is True
    assert report["authority"]["safe"] is True
    assert report["authority"]["installation_authorized"] is False
    assert report["authority"]["service_start_authorized"] is False
    assert report["authority"]["real_orders"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("logical_cpu_count", 2),
        ("total_memory_bytes", 4 * GIB),
        ("available_memory_bytes", 2 * GIB),
        ("disk_free_bytes", 100 * GIB),
    ],
)
def test_capacity_is_fail_closed(field: str, value: int) -> None:
    host = _host()
    host[field] = value
    report = _evaluate(host=host)
    assert report["status"] == "HOST_CAPACITY_BLOCKED"
    check_name = {
        "logical_cpu_count": "logical_cpu",
        "total_memory_bytes": "total_memory",
        "available_memory_bytes": "available_memory",
        "disk_free_bytes": "free_disk",
    }[field]
    assert report["capacity"]["checks"][check_name] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("os_version", "22.04"),
        ("architecture", "aarch64"),
        ("timezone", "Europe/Istanbul"),
        ("ntp_synchronized", False),
    ],
)
def test_platform_mismatch_is_blocked(field: str, value) -> None:
    host = _host()
    host[field] = value
    report = _evaluate(host=host)
    assert report["status"] == "PLATFORM_BLOCKED"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("python_version", [3, 11, 9]),
        ("branch", "feature"),
        ("head_matches_origin", False),
        ("worktree_clean", False),
        ("missing_required_paths", ["deploy/systemd/missing.service"]),
    ],
)
def test_software_drift_is_blocked(field: str, value) -> None:
    software = _software()
    software[field] = value
    report = _evaluate(software=software)
    assert report["status"] == "SOFTWARE_STATE_BLOCKED"


def test_any_authority_expansion_has_highest_priority() -> None:
    authority = _authority()
    authority["real_orders"] = True
    host = _host()
    host["disk_free_bytes"] = 1
    report = _evaluate(host=host, authority=authority)
    assert report["status"] == "AUTHORITY_UNSAFE"


def test_real_config_rejects_authority_drift_and_non_utc_time(tmp_path: Path) -> None:
    config = _policy()
    config["service_start_authorized"] = True
    path = tmp_path / "unsafe.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(path)
    with pytest.raises(ValueError, match="UTC"):
        evaluate_vps_host_admission(
            host=_host(),
            software=_software(),
            authority_flags=_authority(),
            policy=_policy(),
            generated_at=datetime(2026, 10, 2),
        )
