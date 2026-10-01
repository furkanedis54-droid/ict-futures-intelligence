"""Create a hash-pinned VPS install review plan without installing anything."""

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

from data.vps_staging_install_plan import evaluate_staging_install_plan


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_install_plan_v1.json"


def load_config(path: Path = DEFAULT_CONFIG) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    # Exercise complete validation without performing an installation action.
    now = datetime.now(timezone.utc)
    evaluate_staging_install_plan(
        admission={
            "schema_version": 1,
            "policy_version": "vps-host-admission-v1",
            "generated_at": now.isoformat(),
            "status": "BLOCKED",
            "authority": {},
            "software": {},
        },
        software={},
        source_files=[],
        authority_flags=_authority_flags(payload),
        policy=payload,
        generated_at=now,
    )
    return payload


def build_plan(config: dict[str, Any]) -> dict[str, Any]:
    admission_path = _resolve(config["admission_report_path"])
    admission = json.loads(admission_path.read_text(encoding="utf-8"))
    head = _git("rev-parse", "HEAD")
    origin_head = _git("rev-parse", "origin/main")
    software = {
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "head": head,
        "origin_head": origin_head,
        "head_matches_origin": bool(head) and head == origin_head,
        "worktree_clean": _git("status", "--porcelain") == "",
    }
    source_files = []
    for item in config["files"]:
        path = _resolve(item["source"])
        source_files.append(
            {
                "source": item["source"],
                "exists": path.is_file(),
                "sha256": _sha256(path) if path.is_file() else None,
            }
        )
    return evaluate_staging_install_plan(
        admission=admission,
        software=software,
        source_files=source_files,
        authority_flags=_authority_flags(config),
        policy=config,
        generated_at=datetime.now(timezone.utc),
    )


def write_plan(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _authority_flags(config: dict[str, Any]) -> dict[str, bool]:
    return {
        field: config.get(field)
        for field in (
            "installation_authorized",
            "service_start_authorized",
            "data_migration_authorized",
            "daemon_reload_performed",
            "strategy_decisions_changed",
            "paper_orders",
            "real_orders",
        )
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git(*arguments: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *arguments], cwd=ROOT, check=True, capture_output=True, text=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.strip()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    args = parser.parse_args(argv)
    config = load_config(_resolve(args.config))
    report = build_plan(config)
    write_plan(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["status"] == "READY_FOR_EXPLICIT_INSTALL_REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
