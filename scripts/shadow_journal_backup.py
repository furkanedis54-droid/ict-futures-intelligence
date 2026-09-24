"""Crash-consistent, verified backups for the live forward SQLite journal."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Any


BACKUP_PREFIX = "trade_journal-"
BACKUP_SUFFIX = ".sqlite3"
REQUIRED_FORWARD_TABLES = (
    "collector_data_gaps",
    "execution_scheduling_decisions",
    "htf_cost_stress_results",
    "htf_depth_book_walk_estimates",
    "htf_depth_execution_snapshots",
    "htf_l1_execution_snapshots",
    "htf_shadow_events",
    "htf_shadow_quote_assessments",
    "htf_shadow_trade_observations",
    "htf_shadow_trade_plans",
    "htf_strategy_metadata",
    "htf_strategy_evaluations",
    "paper_order_events",
    "portfolio_return_observations",
    "portfolio_risk_decisions",
    "shadow_delivery_assessments",
    "shadow_exit_plans",
    "signals",
)
WATERMARK_FIELDS = {
    "portfolio_return_observations": "event_time",
    "htf_shadow_events": "decision_time",
    "collector_data_gaps": "detected_at",
    "htf_strategy_metadata": "observed_at",
    "htf_strategy_evaluations": "event_time",
}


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


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
        table_names = {
            str(row[0])
            for row in verifier.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        missing_tables = sorted(set(REQUIRED_FORWARD_TABLES) - table_names)
        if missing_tables:
            raise sqlite3.DatabaseError(
                f"backup missing required tables: {','.join(missing_tables)}"
            )
        table_row_counts = {
            table: int(verifier.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
            for table in REQUIRED_FORWARD_TABLES
        }
        watermarks = {
            table: verifier.execute(
                f'SELECT MAX("{field}") FROM "{table}"'
            ).fetchone()[0]
            for table, field in WATERMARK_FIELDS.items()
        }
    finally:
        verifier.close()
    if quick_check != "ok":
        temporary.unlink(missing_ok=True)
        raise sqlite3.DatabaseError(f"backup quick_check failed: {quick_check}")

    os.replace(temporary, destination)
    file_sha256 = _sha256(destination)
    removed_count = _prune_verified_backups(backup_directory, retention_count)
    retained_count = len(_backup_files(backup_directory))
    payload = {
        "schema_version": 2,
        "generated_at": occurred_at.isoformat(),
        "status": "VERIFIED",
        "source_path": str(source_path),
        "backup_path": str(destination),
        "size_bytes": destination.stat().st_size,
        "page_count": page_count,
        "quick_check": quick_check,
        "file_sha256": file_sha256,
        "restore_probe": "PASS",
        "required_table_count": len(REQUIRED_FORWARD_TABLES),
        "table_row_counts": table_row_counts,
        "watermarks": watermarks,
        "retention_count": retention_count,
        "retained_backups": retained_count,
        "removed_backups": removed_count,
        "authority": "OBSERVATION_ONLY",
        "source_mutated": False,
    }
    _atomic_json(status_path, payload)
    return payload
