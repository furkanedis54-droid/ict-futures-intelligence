"""Evaluate EXP-0028 without estimating correlation or beta before readiness."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


MONITOR_MAX_STALENESS_HOURS = 2.0


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def panel_freshness(rows: list[dict], symbols: list[str], *, now: datetime) -> dict:
    """Describe panel liveness without changing the research readiness gate."""
    registered = set(symbols)
    by_time: dict[str, list[dict]] = {}
    for row in rows:
        by_time.setdefault(str(row["event_time"]), []).append(row)
    complete_times = [
        event_time
        for event_time, items in by_time.items()
        if registered.issubset({str(item["symbol"]) for item in items})
    ]
    live_complete_times = [
        event_time
        for event_time in complete_times
        if all(
            str(item["quality"]) == "LIVE"
            for item in by_time[event_time]
            if str(item["symbol"]) in registered
        )
    ]
    latest_observed = max(by_time, default=None)
    latest_complete = max(complete_times, default=None)
    latest_live_complete = max(live_complete_times, default=None)
    latest_available = None
    age_hours = None
    if latest_complete is not None:
        latest_available = max(
            str(item["available_at"]) for item in by_time[latest_complete]
        )
        age_hours = max(
            0.0, (now - _timestamp(latest_available)).total_seconds() / 3600.0
        )
    latest_symbols = (
        {str(item["symbol"]) for item in by_time[latest_observed]}
        if latest_observed is not None else set()
    )
    fresh = age_hours is not None and age_hours <= MONITOR_MAX_STALENESS_HOURS
    return {
        "monitor_only": True,
        "maximum_staleness_hours": MONITOR_MAX_STALENESS_HOURS,
        "status": (
            "FRESH" if fresh else "NO_COMPLETE_PANEL"
            if age_hours is None else "STALE"
        ),
        "latest_observed_event_time": latest_observed,
        "latest_complete_event_time": latest_complete,
        "latest_live_complete_event_time": latest_live_complete,
        "latest_complete_available_at": latest_available,
        "latest_complete_age_hours": age_hours,
        "latest_observed_missing_symbols": sorted(registered - latest_symbols),
        "changes_readiness_decision": False,
    }


def _observations(path: Path, cohort_id: str) -> list[dict]:
    if not path.exists():
        return []
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='portfolio_return_observations'"
        ).fetchone()
        if exists is None:
            return []
        return [dict(row) for row in connection.execute(
            "SELECT * FROM portfolio_return_observations "
            "WHERE cohort_id=? ORDER BY event_time, symbol", (cohort_id,)
        )]
    finally:
        connection.close()


def _unrecovered_gaps(path: Path, registered_at: str) -> int:
    if not path.exists():
        return 0
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='collector_data_gaps'"
        ).fetchone()
        if exists is None:
            return 0
        return int(connection.execute(
            "SELECT COUNT(*) FROM collector_data_gaps "
            "WHERE detected_at>=? AND status!='FULLY_RECOVERED'", (registered_at,)
        ).fetchone()[0])
    finally:
        connection.close()


def run(
    root: Path,
    manifest_path: Path,
    *,
    now: datetime | None = None,
) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cohort_path = root / manifest["cohort_manifest"]
    cohort = json.loads(cohort_path.read_text(encoding="utf-8"))
    static_path = root / manifest["static_portfolio_config"]
    static = json.loads(static_path.read_text(encoding="utf-8"))
    journal_path = root / manifest["journal_path"]
    symbols = cohort["selection"]["symbols_in_registration_rank_order"]
    rows = _observations(journal_path, cohort["cohort_id"])
    evaluated_at = now or datetime.now(timezone.utc)
    by_time: dict[str, set[str]] = {}
    for row in rows:
        by_time.setdefault(row["event_time"], set()).add(row["symbol"])
    complete_hours = sum(set(symbols).issubset(items) for items in by_time.values())
    observed_symbols = sorted({row["symbol"] for row in rows})
    expected_hours = len(by_time)
    coverage = complete_hours / expected_hours if expected_hours else 0.0
    quality = Counter(row["quality"] for row in rows)
    recovered_fraction = quality["RECOVERED"] / len(rows) if rows else 0.0
    rules = manifest["readiness"]
    full_windows = complete_hours // rules["rolling_window_hours"]
    unrecovered = _unrecovered_gaps(journal_path, manifest["registered_at"])
    static_clusters = set(static["symbol_clusters"].values())
    checks = {
        "all_registered_symbols_observed": set(observed_symbols) == set(symbols),
        "minimum_complete_panel_hours": complete_hours >= rules["minimum_complete_panel_hours"],
        "minimum_full_windows": full_windows >= rules["minimum_full_windows"],
        "minimum_panel_coverage": coverage >= rules["minimum_panel_coverage"],
        "maximum_recovered_fraction": bool(rows) and recovered_fraction <= rules["maximum_recovered_fraction"],
        "no_unrecovered_gaps": unrecovered <= rules["maximum_unrecovered_gaps"],
        "static_baseline_is_single_conservative_cluster": len(static_clusters) == 1,
    }
    ready = all(checks.values())
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "READY_FOR_REGISTERED_DEPENDENCE_RESEARCH" if ready else "COLLECTING_FORWARD_DEPENDENCE_PANEL",
        "generated_at": evaluated_at.isoformat(),
        "cohort_id": cohort["cohort_id"],
        "registered_symbols": len(symbols),
        "observed_symbols": len(observed_symbols),
        "observation_rows": len(rows),
        "quality_counts": dict(sorted(quality.items())),
        "distinct_observed_hours": expected_hours,
        "complete_panel_hours": complete_hours,
        "panel_coverage": coverage,
        "recovered_fraction": recovered_fraction,
        "full_rolling_windows": full_windows,
        "unrecovered_gaps_since_registration": unrecovered,
        "operational_freshness": panel_freshness(
            rows, symbols, now=evaluated_at
        ),
        "checks": checks,
        "correlation_or_beta_estimated": False,
        "active_portfolio_policy_changed": False,
        "decision": (
            "Open a new preregistered rolling-dependence experiment; retain the static policy until that experiment passes stability checks."
            if ready else
            "Continue append-only forward return collection. Keep every symbol in the conservative shared-beta cluster and retain all current R caps."
        ),
        "limitations": manifest["limitations"],
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "manifest_sha256": sha256(manifest_path),
            "cohort_manifest_sha256": sha256(cohort_path),
            "static_config_sha256": sha256(static_path),
        },
    }


def markdown(payload: dict) -> str:
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'WAIT'}"
        for name, passed in payload["checks"].items()
    )
    freshness = payload["operational_freshness"]
    freshness_age = freshness["latest_complete_age_hours"]
    freshness_age_text = (
        "N/A" if freshness_age is None else f"{freshness_age:.2f} hours"
    )
    return f"""# {payload['experiment_id']} - Portfolio Dependence Readiness

Status: **{payload['status']}**

- Registered/observed symbols: {payload['registered_symbols']} / {payload['observed_symbols']}
- Observation rows: {payload['observation_rows']}
- Complete hourly panels: {payload['complete_panel_hours']}
- Panel coverage: {payload['panel_coverage']:.1%}
- Full 720-hour windows: {payload['full_rolling_windows']}
- Recovered fraction: {payload['recovered_fraction']:.1%}
- Unrecovered gaps since registration: {payload['unrecovered_gaps_since_registration']}
- Operational freshness: {freshness['status']} ({freshness_age_text})
- Latest complete panel: {freshness['latest_complete_event_time']}
- Latest all-LIVE complete panel: {freshness['latest_live_complete_event_time']}

## Readiness checks

{checks}

## Decision

{payload['decision']}

No correlation or beta was estimated. The active static portfolio policy and
all total, directional, cluster, and symbol risk caps remain unchanged. Panel
freshness is a monitor-only alarm and does not alter the preregistered readiness
decision.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0028-portfolio-dependence-readiness/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(
        markdown(payload), encoding="utf-8"
    )
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
