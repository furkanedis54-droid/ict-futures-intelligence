"""Prepare a replaceable host proposal without starting a staging window."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data.vps_staging_pair import build_host_proposal
from data.vps_staging_window import runtime_snapshot_from_heartbeats


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_pair_v1.json"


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
    def run(*args: str) -> str:
        return subprocess.run(
            ["git", "-c", f"safe.directory={ROOT.as_posix()}", *args],
            cwd=ROOT, check=True, capture_output=True, text=True,
        ).stdout.strip()
    if run("status", "--porcelain"):
        raise ValueError("working tree must be clean")
    if run("branch", "--show-current") != "main":
        raise ValueError("branch must be main")
    revision = run("rev-parse", "HEAD").lower()
    if revision != run("rev-parse", "origin/main").lower():
        raise ValueError("HEAD must equal origin/main")
    return revision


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
    parser.add_argument(
        "--role", required=True, choices=("LOCAL_CANONICAL", "VPS_NON_CANONICAL")
    )
    parser.add_argument("--host-id", default=socket.gethostname())
    parser.add_argument("--window-start", required=True)
    args = parser.parse_args(argv)
    config = _json(_resolve(args.config))
    window_policy = _json(_resolve(config["staging_window_policy_path"]))
    role_key = "local" if args.role == "LOCAL_CANONICAL" else "vps"
    attestation_path = _resolve(window_policy[f"{role_key}_attestation_path"])
    shadow = _json(_resolve(window_policy["shadow_heartbeat_path"]))
    derivatives = _json(
        _resolve(window_policy["derivatives_supervisor_heartbeat_path"])
    )
    health_path = _resolve(config["vps_post_activation_health_path"])
    staging_health = _json(health_path) if args.role == "VPS_NON_CANONICAL" else None
    proposal = build_host_proposal(
        role=args.role,
        host_id=args.host_id,
        revision=_git_revision(),
        window_started_at=datetime.fromisoformat(
            args.window_start.replace("Z", "+00:00")
        ),
        generated_at=datetime.now(timezone.utc),
        runtime=runtime_snapshot_from_heartbeats(shadow, derivatives),
        attestation_absent=not attestation_path.exists(),
        window_policy=window_policy,
        staging_health=staging_health,
        staging_health_sha256=(
            _sha256(health_path) if args.role == "VPS_NON_CANONICAL" else None
        ),
        maximum_staging_health_age_seconds=config["maximum_vps_health_age_seconds"],
    )
    output = _resolve(config[f"{role_key}_proposal_path"])
    _write(output, proposal)
    print(json.dumps(proposal, indent=2, sort_keys=True))
    return 0 if all(proposal["readiness"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
