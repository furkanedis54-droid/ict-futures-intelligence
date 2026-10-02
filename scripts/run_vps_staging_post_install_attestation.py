"""Observe an installed VPS staging package without mutating systemd."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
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

from data.vps_staging_post_install_attestation import evaluate_post_install_attestation


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_post_install_attestation_v1.json"


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _json_if_present(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256_if_present(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_revision() -> str:
    result = subprocess.run(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD"],
        cwd=ROOT, check=True, capture_output=True, text=True,
    )
    return result.stdout.strip().lower()


def _observe_systemd(
    config: dict[str, Any],
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    systemd_analyze = shutil.which("systemd-analyze")
    systemctl = shutil.which("systemctl")
    platform_evidence = {
        "system": platform.system(),
        "systemd_available": systemd_analyze is not None,
        "systemctl_available": systemctl is not None,
    }
    installed_units = []
    for item in config["units"]:
        target = Path(item["target"])
        installed_units.append({
            "target": item["target"],
            "exists": target.is_file(),
            "sha256": _sha256_if_present(target),
        })
    evidence: dict[str, Any] = {
        "verify_return_code": None,
        "manager_reload_required": None,
        "services": [],
    }
    if platform.system() != "Linux" or systemd_analyze is None or systemctl is None:
        return platform_evidence, installed_units, evidence
    targets = [item["target"] for item in config["units"]]
    verify = subprocess.run(
        [systemd_analyze, "verify", *targets],
        check=False, capture_output=True, text=True, timeout=60,
    )
    evidence["verify_return_code"] = verify.returncode
    reload_states: list[bool | None] = []
    for item in config["units"]:
        show = subprocess.run(
            [systemctl, "show", item["unit"], "--property=NeedDaemonReload", "--value"],
            check=False, capture_output=True, text=True, timeout=15,
        )
        raw_reload = show.stdout.strip().lower()
        reload_states.append(
            raw_reload == "yes"
            if show.returncode == 0 and raw_reload in {"yes", "no"}
            else None
        )
        if item["activatable"]:
            active = subprocess.run(
                [systemctl, "is-active", "--quiet", item["unit"]],
                check=False, timeout=15,
            )
            enabled = subprocess.run(
                [systemctl, "is-enabled", "--quiet", item["unit"]],
                check=False, timeout=15,
            )
            evidence["services"].append({
                "unit": item["unit"],
                "active": active.returncode == 0,
                "enabled": enabled.returncode == 0,
            })
    evidence["manager_reload_required"] = (
        any(reload_states) if all(value is not None for value in reload_states) else None
    )
    return platform_evidence, installed_units, evidence


def _write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args(argv)
    config = _json_if_present(_resolve(args.config))
    checklist_path = _resolve(config["execution_checklist_path"])
    platform_evidence, units, systemd_evidence = _observe_systemd(config)
    report = evaluate_post_install_attestation(
        execution_checklist=_json_if_present(checklist_path),
        execution_checklist_sha256=_sha256_if_present(checklist_path),
        current_revision=_git_revision(),
        platform_evidence=platform_evidence,
        installed_units=units,
        systemd_evidence=systemd_evidence,
        policy=config,
        generated_at=datetime.now(timezone.utc),
    )
    _write(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["installation_completed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
