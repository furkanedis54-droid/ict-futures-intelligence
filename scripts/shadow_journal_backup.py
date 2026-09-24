"""Crash-consistent, verified backups for the live forward SQLite journal."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
from typing import Any


BACKUP_PREFIX = "trade_journal-"
BACKUP_SUFFIX = ".sqlite3"


def _atomic_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def _backup_files(backup_directory: Path) -> list[Path]:
    return sorted(
        backup_directory.glob(f"{BACKUP_PREFIX}*{BACKUP_SUFFIX}"),
        key=lambda path: path.name,
        reverse=True,
    )


def _prune_verified_backups(backup_directory: Path, retention_count: int) -> int:
    resolved_directory = backup_directory.resolve()
    removed = 0
    for path in _backup_files(backup_directory)[retention_count:]:
        if path.resolve().parent != resolved_directory:
            raise ValueError("backup retention target escaped backup directory")
        path.unlink()
        removed += 1
    return removed


def create_verified_backup(
    source_path: Path,
    backup_directory: Path,
    status_path: Path,
    *,
    now: datetime,
    retention_count: int,
) -> dict[str, Any]:
    """Create and verify one online SQLite backup before bounded retention."""
    if retention_count <= 0:
        raise ValueError("retention_count must be positive")
    if not source_path.exists():
        raise FileNotFoundError(source_path)
    occurred_at = now.astimezone(timezone.utc)
    backup_directory.mkdir(parents=True, exist_ok=True)
    filename = occurred_at.strftime(f"{BACKUP_PREFIX}%Y%m%dT%H%M%SZ{BACKUP_SUFFIX}")
    destination = backup_directory / filename
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    if temporary.exists():
        temporary.unlink()

    source = sqlite3.connect(
        f"file:{source_path.as_posix()}?mode=ro", uri=True, timeout=30
    )
    target = sqlite3.connect(temporary, timeout=30)
    try:
        source.execute("PRAGMA busy_timeout=30000")
        target.execute("PRAGMA busy_timeout=30000")
        source.backup(target)
        target.commit()
    finally:
        target.close()
        source.close()

    verifier = sqlite3.connect(
        f"file:{temporary.as_posix()}?mode=ro", uri=True, timeout=30
    )
    try:
        quick_check = str(verifier.execute("PRAGMA quick_check").fetchone()[0])
        page_count = int(verifier.execute("PRAGMA page_count").fetchone()[0])
    finally:
        verifier.close()
    if quick_check != "ok":
        temporary.unlink(missing_ok=True)
        raise sqlite3.DatabaseError(f"backup quick_check failed: {quick_check}")

    os.replace(temporary, destination)
    removed_count = _prune_verified_backups(backup_directory, retention_count)
    retained_count = len(_backup_files(backup_directory))
    payload = {
        "schema_version": 1,
        "generated_at": occurred_at.isoformat(),
        "status": "VERIFIED",
        "source_path": str(source_path),
        "backup_path": str(destination),
        "size_bytes": destination.stat().st_size,
        "page_count": page_count,
        "quick_check": quick_check,
        "retention_count": retention_count,
        "retained_backups": retained_count,
        "removed_backups": removed_count,
        "authority": "OBSERVATION_ONLY",
        "source_mutated": False,
    }
    _atomic_json(status_path, payload)
    return payload
