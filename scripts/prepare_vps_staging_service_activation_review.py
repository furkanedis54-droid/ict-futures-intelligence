"""Prepare VPS staging activation/rollback argv without executing systemd."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data.vps_staging_service_activation_review import build_service_activation_review


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_service_activation_review_v1.json"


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
    attestation_path = _resolve(config["installation_attestation_path"])
    report = build_service_activation_review(
        execution_checklist=_json_if_present(checklist_path),
        execution_checklist_sha256=_sha256_if_present(checklist_path),
        installation_attestation=_json_if_present(attestation_path),
        installation_attestation_sha256=_sha256_if_present(attestation_path),
        current_revision=_git_revision(),
        policy=config,
        generated_at=datetime.now(timezone.utc),
    )
    _write(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "READY_FOR_EXPLICIT_ACTIVATION_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
