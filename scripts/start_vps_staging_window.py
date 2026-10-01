"""Create one immutable, observation-only VPS staging-window start record."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from data.vps_staging_window import (
    create_start_attestation,
    make_ledger_entry,
    runtime_snapshot_from_heartbeats,
    validate_ledger,
)
from data.vps_staging_pair import validate_pair_plan_for_host


DEFAULT_CONFIG = ROOT / "configs/operations/vps_staging_window_v1.json"


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("window start must use UTC")
    return parsed


def _git_state() -> str:
    def run(*args: str) -> str:
        result = subprocess.run(
            ["git", "-c", f"safe.directory={ROOT.as_posix()}", *args],
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        return result.stdout.strip()

    if run("status", "--porcelain"):
        raise ValueError("working tree must be clean before staging starts")
    if run("branch", "--show-current") != "main":
        raise ValueError("staging must start from main")
    revision = run("rev-parse", "HEAD").lower()
    if revision != run("rev-parse", "origin/main").lower():
        raise ValueError("HEAD must equal origin/main before staging starts")
    return revision


def _load_ledger(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    entries: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise ValueError(f"blank ledger line at {line_number}")
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"invalid ledger line at {line_number}")
        entries.append(value)
    validate_ledger(entries)
    return entries


def _write_exclusive(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def _append_entry(path: Path, entry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(encoded)
        handle.flush()
        os.fsync(handle.fileno())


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
    now = datetime.now(timezone.utc)
    attestation_path = _resolve(
        config[
            "local_attestation_path"
            if args.role == "LOCAL_CANONICAL"
            else "vps_attestation_path"
        ]
    )
    ledger_path = _resolve(
        config[
            "local_ledger_path"
            if args.role == "LOCAL_CANONICAL"
            else "vps_ledger_path"
        ]
    )
    if attestation_path.exists():
        raise FileExistsError(
            "start attestation already exists; do not overwrite a staging window"
        )
    shadow = _json(_resolve(config["shadow_heartbeat_path"]))
    derivatives = _json(
        _resolve(config["derivatives_supervisor_heartbeat_path"])
    )
    revision = _git_state()
    window_started_at = _utc(args.window_start)
    pair_plan = _json(_resolve(config["pair_plan_path"]))
    validate_pair_plan_for_host(
        pair_plan,
        role=args.role,
        host_id=args.host_id,
        revision=revision,
        window_started_at=window_started_at,
    )
    attestation = create_start_attestation(
        role=args.role,
        host_id=args.host_id,
        revision=revision,
        window_started_at=window_started_at,
        generated_at=now,
        runtime=runtime_snapshot_from_heartbeats(shadow, derivatives),
        policy=config,
    )
    entries = _load_ledger(ledger_path)
    entry = make_ledger_entry(
        attestation,
        sequence=len(entries) + 1,
        previous_entry_sha256=(entries[-1]["entry_sha256"] if entries else None),
    )
    validate_ledger([*entries, entry])
    # The immutable attestation is created before the audit append. Either
    # partial state fails future continuity validation and requires review.
    _write_exclusive(attestation_path, attestation)
    _append_entry(ledger_path, entry)
    validate_ledger([*entries, entry])
    print(json.dumps(attestation, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
