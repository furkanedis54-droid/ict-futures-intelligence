"""Build the outcome-independent BTC regime coverage summary from a backup."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from data.derivative_regime_summary import RegimeBar, RegimePolicy, summarize_regime


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs" / "operations" / "derivative_regime_summary_v1.json"


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("timestamp must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("unexpected regime summary schema_version")
    if payload.get("policy_id") != "DERIVATIVE_REGIME_SUMMARY_V1":
        raise ValueError("unexpected regime summary policy_id")
    if payload.get("authority") != "OUTCOME_INDEPENDENT_SCOPE_DESCRIPTION_ONLY":
        raise ValueError("regime summary authority must remain descriptive")
    if payload.get("subject") != "BTCUSDT":
        raise ValueError("V1 regime subject must be BTCUSDT")
    for field in (
        "strategy_candidates_read", "annotation_rows_read", "outcomes_read",
        "strategy_decisions_changed", "runtime_changed", "paper_orders", "real_orders",
    ):
        if payload.get(field) is not False:
            raise ValueError(f"{field} must be false")
    RegimePolicy.from_mapping(payload)
    return payload


def load_bars(config: dict[str, Any]) -> tuple[list[RegimeBar], datetime, dict[str, Any]]:
    backup_status = json.loads(
        _resolve(config["backup_status_path"]).read_text(encoding="utf-8")
    )
    backup = Path(str(backup_status["backup_path"])).resolve()
    allowed = (ROOT / "data" / "backups" / "derivatives_sidecar").resolve()
    if backup.parent != allowed or not backup.is_file():
        raise ValueError("backup path must be an existing file in the frozen directory")
    if any(Path(str(backup) + suffix).exists() for suffix in ("-wal", "-shm", "-journal")):
        raise ValueError("regime summary requires a closed immutable backup")
    if backup_status.get("status") != "VERIFIED":
        raise ValueError("regime summary requires a verified backup")
    if _sha256(backup) != backup_status.get("sha256"):
        raise ValueError("backup hash mismatch")
    cutoff = _utc(str(backup_status["input_cutoff"]))
    uri = f"file:{quote(backup.as_posix(), safe='/:')}?mode=ro&immutable=1"
    connection = sqlite3.connect(uri, uri=True, timeout=30)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA query_only=ON")
        if str(connection.execute("PRAGMA quick_check").fetchone()[0]) != "ok":
            raise ValueError("backup quick_check failed")
        rows = connection.execute(
            """SELECT event_at,available_at,open,high,low,close,quote_volume,quality
               FROM perpetual_klines_5m
               WHERE symbol=? AND event_at<? AND available_at<=?
               ORDER BY event_at""",
            (config["subject"], cutoff.isoformat(), cutoff.isoformat()),
        ).fetchall()
    finally:
        connection.close()
    bars = [
        RegimeBar(
            event_at=_utc(row["event_at"]),
            available_at=_utc(row["available_at"]),
            open=Decimal(row["open"]), high=Decimal(row["high"]),
            low=Decimal(row["low"]), close=Decimal(row["close"]),
            quote_volume=Decimal(row["quote_volume"]), quality=row["quality"],
        )
        for row in rows
    ]
    evidence = {
        "backup_path": str(backup),
        "backup_sha256": backup_status["sha256"],
        "input_cutoff": cutoff.isoformat(),
        "btc_bar_count": len(bars),
    }
    return bars, cutoff, evidence


def build_report(config: dict[str, Any]) -> dict[str, Any]:
    bars, cutoff, evidence = load_bars(config)
    report = summarize_regime(
        bars, cutoff_at=cutoff, policy=RegimePolicy.from_mapping(config)
    )
    return {**report, "source_evidence": evidence}


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def main() -> int:
    config = load_config()
    report = build_report(config)
    write_report(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
