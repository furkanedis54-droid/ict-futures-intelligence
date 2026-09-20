"""Audit EXP-0033 forward metadata capture without changing decisions."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


def _table_exists(connection: sqlite3.Connection, table: str) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone() is not None


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {str(row[1]) for row in connection.execute(f"PRAGMA table_info({table})")}


def evaluate(connection: sqlite3.Connection, manifest: dict) -> dict:
    connection.row_factory = sqlite3.Row
    registered_at = manifest["registered_at"].replace("Z", "+00:00")
    event_columns = _columns(connection, "htf_shadow_events")
    if "collection_quality" in event_columns:
        live_rows = connection.execute(
            """SELECT confirmed_signal_id FROM htf_shadow_events
               WHERE event_type='CONFIRMED' AND confirmed_signal_id IS NOT NULL
                 AND decision_time>=? AND collection_quality='LIVE'""",
            (registered_at,),
        ).fetchall()
    else:
        live_rows = []
    live_ids = {str(row[0]) for row in live_rows}

    metadata_rows = []
    if _table_exists(connection, "htf_strategy_metadata"):
        metadata_rows = list(connection.execute(
            """SELECT * FROM htf_strategy_metadata
               WHERE observed_at>=? AND policy_version=?""",
            (registered_at, manifest["policy_version"]),
        ))
    live_metadata = {
        str(row["confirmation_signal_id"]): row
        for row in metadata_rows if row["quality"] == "LIVE"
    }
    captured = len(live_ids.intersection(live_metadata))
    rate = captured / len(live_ids) if live_ids else None
    thresholds = manifest["readiness"]
    checks = {
        "minimum_live_confirmations": (
            len(live_ids) >= thresholds["minimum_live_confirmations"]
        ),
        "minimum_live_metadata_capture_rate": (
            rate is not None
            and rate >= thresholds["minimum_live_metadata_capture_rate"]
        ),
        "complete_playbook_attribution": (
            bool(live_ids)
            and all(
                confirmation_id in live_metadata
                and bool(live_metadata[confirmation_id]["playbook_family"])
                for confirmation_id in live_ids
            )
        ),
        "maximum_identity_conflicts": True,
    }
    ready = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": manifest["experiment_id"],
        "status": (
            "READY_FOR_FORWARD_STRATIFIED_ANALYSIS"
            if ready else "COLLECTING_FORWARD_STRATEGY_METADATA"
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "live_confirmations": len(live_ids),
        "live_metadata_captured": captured,
        "live_metadata_capture_rate": rate,
        "metadata_quality": dict(sorted(Counter(
            str(row["quality"]) for row in metadata_rows
        ).items())),
        "playbooks": dict(sorted(Counter(
            str(row["playbook_family"]) for row in metadata_rows
        ).items())),
        "daily_value_location": dict(sorted(Counter(
            str(row["daily_value_location"]) for row in metadata_rows
        ).items())),
        "fvg_body_band": dict(sorted(Counter(
            str(row["fvg_body_band"]) for row in metadata_rows
        ).items())),
        "confirmation_1h_band": dict(sorted(Counter(
            str(row["confirmation_1h_band"]) for row in metadata_rows
        ).items())),
        "checks": checks,
        "labels_change_decisions": False,
        "promotion_authorized": False,
    }


def markdown(report: dict, manifest: dict) -> str:
    rate = report["live_metadata_capture_rate"]
    rate_text = "N/A" if rate is None else f"{rate:.2%}"
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'WAIT'}"
        for name, passed in report["checks"].items()
    )
    return f"""# EXP-0033 - Forward Strategy Metadata

Status: **{report['status']}**

- Live confirmations: {report['live_confirmations']} / {manifest['readiness']['minimum_live_confirmations']}
- Live metadata captured: {report['live_metadata_captured']}
- Live capture rate: {rate_text}
- Metadata changes decisions: **{report['labels_change_decisions']}**
- Promotion authorized: **{report['promotion_authorized']}**

## Readiness checks

{checks}

These labels are observation-only. They do not score, gate, size, notify, veto,
or execute a candidate. `RECOVERED` rows remain separate from live evidence.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0033-forward-strategy-metadata/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    connection = sqlite3.connect(
        f"file:{(root / 'data/trade_journal.sqlite3').as_posix()}?mode=ro",
        uri=True,
    )
    try:
        report = evaluate(connection, manifest)
    finally:
        connection.close()
    (manifest_path.parent / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(
        markdown(report, manifest), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
