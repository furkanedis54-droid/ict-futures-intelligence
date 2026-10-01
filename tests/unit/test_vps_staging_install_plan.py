from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path

import pytest

from data.vps_staging_install_plan import evaluate_staging_install_plan
from scripts.prepare_vps_staging_install_plan import load_config


NOW = datetime(2026, 10, 2, 12, 0, tzinfo=timezone.utc)


def _policy() -> dict:
    return load_config()


def _authority() -> dict[str, bool]:
    return {
        "installation_authorized": False,
        "service_start_authorized": False,
        "data_migration_authorized": False,
        "daemon_reload_performed": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def _admission(*, generated_at: datetime = NOW) -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-host-admission-v1",
        "generated_at": generated_at.isoformat(),
        "status": "READY_FOR_STAGING_INSTALL_REVIEW",
        "software": {"head": "a" * 40},
        "authority": {
            "safe": True,
            "installation_authorized": False,
            "service_start_authorized": False,
            "data_migration_authorized": False,
            "paper_orders": False,
            "real_orders": False,
        },
    }


def _software() -> dict:
    return {
        "branch": "main",
        "head": "a" * 40,
        "origin_head": "a" * 40,
        "head_matches_origin": True,
        "worktree_clean": True,
    }


def _source_files(policy: dict) -> list[dict]:
    return [
        {
            "source": item["source"],
            "exists": True,
            "sha256": hashlib.sha256(item["source"].encode()).hexdigest(),
        }
        for item in policy["files"]
    ]


def _evaluate(*, admission=None, software=None, sources=None, authority=None, policy=None):
    selected_policy = policy or _policy()
    return evaluate_staging_install_plan(
        admission=admission or _admission(),
        software=software or _software(),
        source_files=sources or _source_files(selected_policy),
        authority_flags=authority or _authority(),
        policy=selected_policy,
        generated_at=NOW,
    )


def test_ready_plan_is_hash_pinned_but_does_not_install() -> None:
    report = _evaluate()
    assert report["status"] == "READY_FOR_EXPLICIT_INSTALL_REVIEW"
    assert report["admission"]["safe"] is True
    assert report["software"]["safe"] is True
    assert report["source_bundle"]["safe"] is True
    assert report["authority"]["safe"] is True
    assert report["authority"]["installation_authorized"] is False
    assert report["authority"]["service_start_authorized"] is False
    assert report["authority"]["daemon_reload_performed"] is False
    assert all(row["hash_valid"] for row in report["source_bundle"]["files"])


@pytest.mark.parametrize(
    "mutation",
    [
        {"status": "HOST_CAPACITY_BLOCKED"},
        {"generated_at": (NOW - timedelta(seconds=901)).isoformat()},
        {"generated_at": (NOW + timedelta(seconds=61)).isoformat()},
        {"authority": {"safe": False}},
    ],
)
def test_admission_failure_or_staleness_blocks_plan(mutation: dict) -> None:
    admission = _admission()
    admission.update(mutation)
    report = _evaluate(admission=admission)
    assert report["status"] == "ADMISSION_BLOCKED"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("branch", "feature"),
        ("head", "b" * 40),
        ("head_matches_origin", False),
        ("worktree_clean", False),
    ],
)
def test_git_drift_blocks_plan(field: str, value) -> None:
    software = _software()
    software[field] = value
    report = _evaluate(software=software)
    assert report["status"] == "SOFTWARE_STATE_BLOCKED"


def test_missing_extra_or_invalid_hash_blocks_source_bundle() -> None:
    policy = _policy()
    sources = _source_files(policy)
    sources[0]["sha256"] = "not-a-hash"
    report = _evaluate(sources=sources, policy=policy)
    assert report["status"] == "SOURCE_BUNDLE_BLOCKED"

    sources = _source_files(policy)[:-1]
    report = _evaluate(sources=sources, policy=policy)
    assert report["status"] == "SOURCE_BUNDLE_BLOCKED"

    sources = _source_files(policy)
    sources.append({"source": "deploy/systemd/extra.service", "exists": True, "sha256": "a" * 64})
    report = _evaluate(sources=sources, policy=policy)
    assert report["status"] == "SOURCE_BUNDLE_BLOCKED"


def test_runtime_authority_expansion_has_highest_priority() -> None:
    authority = _authority()
    authority["service_start_authorized"] = True
    admission = _admission()
    admission["status"] = "PLATFORM_BLOCKED"
    report = _evaluate(admission=admission, authority=authority)
    assert report["status"] == "AUTHORITY_UNSAFE"


def test_config_rejects_mutating_authority_and_target_escape(tmp_path: Path) -> None:
    config = _policy()
    config["installation_authorized"] = True
    path = tmp_path / "unsafe.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="installation_authorized"):
        load_config(path)

    config = _policy()
    config["files"][0]["target"] = "/tmp/escaped.service"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError, match="target"):
        load_config(path)
