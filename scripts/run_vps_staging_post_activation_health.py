"""Read VPS staging service/runtime health without mutating the host."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import sqlite3
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data.vps_staging_post_activation_health import evaluate_post_activation_health


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_post_activation_health_v1.json"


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


def _service_observations(config: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    systemctl = shutil.which("systemctl")
    platform_evidence = {
        "system": platform.system(),
        "systemctl_available": systemctl is not None,
    }
    states: list[dict[str, Any]] = []
    if platform.system() != "Linux" or systemctl is None:
        return platform_evidence, states
    for unit in config["services"]:
        active = subprocess.run(
            [systemctl, "is-active", "--quiet", unit],
            check=False, timeout=15,
        )
        enabled = subprocess.run(
            [systemctl, "is-enabled", "--quiet", unit],
            check=False, timeout=15,
        )
        states.append({
            "unit": unit,
            "active": active.returncode == 0,
            "enabled": enabled.returncode == 0,
        })
    return platform_evidence, states


def _quick_check(path: Path) -> str | None:
    if not path.is_file():
        return None
    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    try:
        with sqlite3.connect(uri, uri=True, timeout=5) as connection:
            row = connection.execute("PRAGMA quick_check").fetchone()
        return row[0] if row else None
    except sqlite3.Error:
        return None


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
    post_path = _resolve(config["post_install_attestation_path"])
    review_path = _resolve(config["activation_review_path"])
    platform_evidence, service_states = _service_observations(config)
    report = evaluate_post_activation_health(
        post_install=_json_if_present(post_path),
        post_install_sha256=_sha256_if_present(post_path),
        activation_review=_json_if_present(review_path),
        activation_review_sha256=_sha256_if_present(review_path),
        current_revision=_git_revision(),
        platform_evidence=platform_evidence,
        service_states=service_states,
        shadow_heartbeat=_json_if_present(_resolve(config["shadow_heartbeat_path"])),
        derivatives_heartbeat=_json_if_present(_resolve(config["derivatives_heartbeat_path"])),
        database_checks={
            "shadow": _quick_check(_resolve(config["shadow_database_path"])),
            "derivatives": _quick_check(_resolve(config["derivatives_database_path"])),
        },
        policy=config,
        generated_at=datetime.now(timezone.utc),
    )
    _write(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "READY_FOR_NON_CANONICAL_STAGING_WINDOW_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
