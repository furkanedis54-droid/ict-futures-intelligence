"""Render reviewed VPS install argv without executing any command."""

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

from data.vps_staging_execution_checklist import build_execution_checklist


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_execution_checklist_v1.json"


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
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
    config = _json(_resolve(args.config))
    plan_path = _resolve(config["install_plan_path"])
    install_policy = _json(_resolve(config["install_plan_policy_path"]))
    current_sources = []
    for item in install_policy["files"]:
        path = _resolve(item["source"])
        current_sources.append({
            "source": item["source"],
            "exists": path.is_file(),
            "sha256": _sha256(path) if path.is_file() else None,
        })
    report = build_execution_checklist(
        install_plan=_json(plan_path),
        install_plan_sha256=_sha256(plan_path),
        current_revision=_git_revision(),
        current_sources=current_sources,
        policy=config,
        generated_at=datetime.now(timezone.utc),
    )
    _write(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "READY_FOR_EXPLICIT_COMMAND_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
