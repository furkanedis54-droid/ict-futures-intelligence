"""Evaluate EXP-0037 strategy-pipeline liveness from append-only facts."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def evaluate(
    connection: sqlite3.Connection,
    manifest: dict,
    *,
    expected_symbols: set[str],
    now: datetime,
) -> dict:
    connection.row_factory = sqlite3.Row
    registered_at = _timestamp(manifest["registered_at"])
    schema_available = connection.execute(
        """SELECT 1 FROM sqlite_master
           WHERE type='table' AND name='htf_strategy_evaluations'"""
    ).fetchone() is not None
    rows = []
    if schema_available:
        rows = [
            dict(row)
            for row in connection.execute("SELECT * FROM htf_strategy_evaluations")
            if row["cohort_id"] == manifest["cohort_id"]
            and row["timeframe"] == manifest["timeframe"]
            and row["policy_version"] == manifest["policy_version"]
            and row["strategy_policy_version"] == manifest["strategy_policy_version"]
            and _timestamp(row["available_at"]) >= registered_at
        ]
    live = [row for row in rows if row["quality"] == "LIVE"]
    recovered = [row for row in rows if row["quality"] == "RECOVERED"]
    by_event: dict[str, list[dict]] = defaultdict(list)
    for row in live:
        by_event[str(row["event_time"])].append(row)
    complete = []
    for event_time, group in by_event.items():
        symbols = {str(row["symbol"]) for row in group}
        if symbols == expected_symbols:
            complete.append((event_time, group))
    complete.sort(key=lambda item: item[0])

    latest_event_time = max(by_event) if by_event else None
    latest_rows = by_event.get(latest_event_time, []) if latest_event_time else []
    latest_symbols = {str(row["symbol"]) for row in latest_rows}
    latest_coverage = (
        len(latest_symbols & expected_symbols) / len(expected_symbols)
        if expected_symbols else None
    )
    latest_complete = complete[-1] if complete else None
    latest_complete_age_hours = None
    if latest_complete is not None:
        latest_complete_age_hours = max(
            0.0,
            (
                now
                - max(_timestamp(row["available_at"]) for row in latest_complete[1])
            ).total_seconds() / 3600.0,
        )

    status_counts = Counter(str(row["status"]) for row in live)
    error_types = Counter(
        str(row["error_type"]) for row in live if row["error_type"] is not None
    )
    rules = manifest["readiness"]
    checks = {
        "schema_available": schema_available,
        "minimum_complete_live_hours": (
            len(complete) >= rules["minimum_complete_live_hours"]
        ),
        "minimum_latest_symbol_coverage": (
            latest_coverage is not None
            and latest_coverage >= rules["minimum_latest_symbol_coverage"]
        ),
        "maximum_latest_complete_age_hours": (
            latest_complete_age_hours is not None
            and latest_complete_age_hours
            <= rules["maximum_latest_complete_age_hours"]
        ),
        "maximum_live_pipeline_errors": (
            status_counts["PIPELINE_ERROR"]
            <= rules["maximum_live_pipeline_errors"]
        ),
        "maximum_live_source_not_ready": (
            status_counts["SOURCE_NOT_READY"]
            <= rules["maximum_live_source_not_ready"]
        ),
        "registered_symbol_set_only": all(
            str(row["symbol"]) in expected_symbols for row in rows
        ),
    }
    ready = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": manifest["experiment_id"],
        "status": (
            "READY_STRATEGY_PIPELINE_LIVENESS"
            if ready else "COLLECTING_STRATEGY_PIPELINE_LIVENESS"
        ),
        "generated_at": now.astimezone(timezone.utc).isoformat(),
        "expected_symbols": len(expected_symbols),
        "schema_available": schema_available,
        "observations": len(rows),
        "live_observations": len(live),
        "recovered_observations": len(recovered),
        "complete_live_hours": len(complete),
        "latest_observed_event_time": latest_event_time,
        "latest_observed_symbols": len(latest_symbols),
        "latest_observed_missing_symbols": sorted(expected_symbols - latest_symbols),
        "latest_symbol_coverage": latest_coverage,
        "latest_complete_event_time": latest_complete[0] if latest_complete else None,
        "latest_complete_age_hours": latest_complete_age_hours,
        "live_status_counts": dict(sorted(status_counts.items())),
        "live_error_types": dict(sorted(error_types.items())),
        "checks": checks,
        "strategy_decisions_changed": False,
        "edge_claim_authorized": False,
        "promotion_authorized": False,
    }


def markdown(report: dict) -> str:
    coverage = report["latest_symbol_coverage"]
    coverage_text = "N/A" if coverage is None else f"{coverage:.2%}"
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'WAIT'}"
        for name, passed in report["checks"].items()
    )
    statuses = "\n".join(
        f"- `{name}`: {count}"
        for name, count in report["live_status_counts"].items()
    ) or "- No LIVE observations yet."
    return f"""# EXP-0037 - Strategy Pipeline Liveness

Status: **{report['status']}**

- Complete LIVE hours: {report['complete_live_hours']}
- Latest symbol coverage: {coverage_text}
- Latest complete age: {report['latest_complete_age_hours']}
- LIVE / RECOVERED observations: {report['live_observations']} / {report['recovered_observations']}
- Strategy decisions changed: **{report['strategy_decisions_changed']}**

## LIVE statuses

{statuses}

## Readiness checks

{checks}

This operational gate proves that the frozen strategy pipeline was visited for
every expected symbol. It does not establish edge, profitability, or promotion
authority and it cannot change any trading decision.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0037-strategy-pipeline-liveness/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    selection = json.loads(
        (root / manifest["cohort_manifest"]).read_text(encoding="utf-8")
    )["selection"]
    expected = set(selection["symbols_in_registration_rank_order"])
    connection = sqlite3.connect(
        f"file:{(root / manifest['journal_path']).as_posix()}?mode=ro", uri=True
    )
    try:
        report = evaluate(
            connection, manifest, expected_symbols=expected,
            now=datetime.now(timezone.utc),
        )
    finally:
        connection.close()
    (manifest_path.parent / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(
        markdown(report), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
