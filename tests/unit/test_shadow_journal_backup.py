from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3

from scripts.shadow_journal_backup import (
    REQUIRED_FORWARD_TABLES,
    WATERMARK_FIELDS,
    create_verified_backup,
)


def test_online_backup_is_verified_and_retention_is_bounded(tmp_path: Path) -> None:
    source_path = tmp_path / "journal.sqlite3"
    backup_directory = tmp_path / "backups"
    status_path = tmp_path / "status" / "latest.json"
    source = sqlite3.connect(source_path)
    source.execute("CREATE TABLE facts (id INTEGER PRIMARY KEY, value TEXT)")
    for table in REQUIRED_FORWARD_TABLES:
        watermark = WATERMARK_FIELDS.get(table)
        columns = f'id INTEGER PRIMARY KEY, "{watermark}" TEXT' if watermark else "id INTEGER PRIMARY KEY"
        source.execute(f'CREATE TABLE "{table}" ({columns})')
    source.commit()
    started_at = datetime(2026, 9, 24, tzinfo=timezone.utc)

    try:
        for offset in range(3):
            source.execute("INSERT INTO facts (value) VALUES (?)", (f"fact-{offset}",))
            source.execute(
                "INSERT INTO portfolio_return_observations (event_time) VALUES (?)",
                ((started_at + timedelta(days=offset)).isoformat(),),
            )
            source.commit()
            result = create_verified_backup(
                source_path,
                backup_directory,
                status_path,
                now=started_at + timedelta(days=offset),
                retention_count=2,
            )
    finally:
        source.close()

    backups = sorted(backup_directory.glob("trade_journal-*.sqlite3"))
    assert [path.name for path in backups] == [
        "trade_journal-20260925T000000Z.sqlite3",
        "trade_journal-20260926T000000Z.sqlite3",
    ]
    assert result["status"] == "VERIFIED"
    assert result["quick_check"] == "ok"
    assert result["retained_backups"] == 2
    assert result["removed_backups"] == 1
    assert result["source_mutated"] is False
    assert result["restore_probe"] == "PASS"
    assert result["required_table_count"] == len(REQUIRED_FORWARD_TABLES)
    assert result["table_row_counts"]["portfolio_return_observations"] == 3
    assert result["watermarks"]["portfolio_return_observations"] == (
        started_at + timedelta(days=2)
    ).isoformat()
    assert result["file_sha256"] == hashlib.sha256(
        backups[-1].read_bytes()
    ).hexdigest()

    latest = sqlite3.connect(f"file:{backups[-1].as_posix()}?mode=ro", uri=True)
    try:
        assert latest.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        assert latest.execute("SELECT COUNT(*) FROM facts").fetchone()[0] == 3
    finally:
        latest.close()

    status = json.loads(status_path.read_text(encoding="utf-8"))
    assert status["backup_path"] == str(backups[-1])
    assert status["authority"] == "OBSERVATION_ONLY"
