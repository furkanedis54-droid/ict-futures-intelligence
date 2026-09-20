"""Run EXP-0034 playbook-specific forward attribution without promotion."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _rows(connection: sqlite3.Connection, table: str) -> list[dict]:
    return [dict(row) for row in connection.execute(f"SELECT * FROM {table}")]


def _performance(rows: list[dict]) -> dict:
    ordered = sorted(rows, key=lambda row: (row["observed_at"], row["trade_id"]))
    values = [float(row["net_r"]) for row in ordered]
    if not values:
        return {
            "count": 0, "net_r": None, "expectancy_r": None,
            "profit_factor": None, "max_drawdown_r": None, "win_rate": None,
        }
    gains = sum(value for value in values if value > 0)
    losses = abs(sum(value for value in values if value < 0))
    equity = peak = drawdown = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    return {
        "count": len(values),
        "net_r": sum(values),
        "expectancy_r": sum(values) / len(values),
        "profit_factor": gains / losses if losses else None,
        "max_drawdown_r": drawdown,
        "win_rate": sum(value > 0 for value in values) / len(values),
    }


def _sample(rows: list[dict], rules: dict) -> dict:
    ordered = sorted(rows, key=lambda row: (row["observed_at"], row["trade_id"]))
    symbol_counts = Counter(str(row["symbol"]) for row in ordered)
    split = len(ordered) // 2
    first, second = ordered[:split], ordered[split:]
    maximum_fraction = (
        max(symbol_counts.values()) / len(ordered) if ordered else None
    )
    checks = {
        "minimum_trades": len(ordered) >= rules["minimum_closed_per_contrast_arm"],
        "minimum_symbols": len(symbol_counts) >= rules["minimum_symbols_per_contrast_arm"],
        "maximum_single_symbol_fraction": (
            maximum_fraction is not None
            and maximum_fraction <= rules["maximum_single_symbol_fraction"]
        ),
        "minimum_first_half": (
            len(first) >= rules["minimum_trades_per_chronological_half"]
        ),
        "minimum_second_half": (
            len(second) >= rules["minimum_trades_per_chronological_half"]
        ),
    }
    return {
        "metrics": _performance(ordered),
        "symbols": dict(sorted(symbol_counts.items())),
        "maximum_single_symbol_fraction": maximum_fraction,
        "chronological_halves": {
            "first": _performance(first),
            "second": _performance(second),
        },
        "checks": checks,
        "ready": all(checks.values()),
    }


def evaluate(
    connection: sqlite3.Connection,
    manifest: dict,
    *,
    core_symbols: set[str],
    extension_symbols: set[str],
) -> dict:
    connection.row_factory = sqlite3.Row
    registered_at = _timestamp(manifest["registered_at"])
    plans = {
        str(row["id"]): row
        for row in _rows(connection, "htf_shadow_trade_plans")
        if _timestamp(row["opened_at"]) >= registered_at
    }
    latest = {}
    for row in _rows(connection, "htf_shadow_trade_observations"):
        trade_id = str(row["trade_id"])
        if trade_id not in plans:
            continue
        current = latest.get(trade_id)
        if current is None or (row["observed_at"], row["id"]) > (
            current["observed_at"], current["id"]
        ):
            latest[trade_id] = row
    closed = {
        trade_id: row for trade_id, row in latest.items()
        if row["outcome"] != "OPEN" and row["net_r"] is not None
    }
    metadata = {
        str(row["confirmation_signal_id"]): row
        for row in _rows(connection, "htf_strategy_metadata")
        if row["quality"] == "LIVE"
        and row["policy_version"] == manifest["metadata_policy_version"]
        and _timestamp(row["observed_at"]) >= registered_at
    }
    records = []
    for trade_id, outcome in closed.items():
        plan = plans[trade_id]
        context = metadata.get(str(plan["confirmation_signal_id"]))
        if context is None:
            continue
        symbol = str(plan["symbol"])
        bucket = (
            "CORE_60" if symbol in core_symbols
            else "EXTENSION_40" if symbol in extension_symbols
            else "OUTSIDE_REGISTERED_COHORT"
        )
        records.append({
            **outcome,
            "symbol": symbol,
            "cohort_bucket": bucket,
            "playbook_family": str(context["playbook_family"]),
            "daily_value_location": str(context["daily_value_location"]),
            "fvg_body_band": str(context["fvg_body_band"]),
            "confirmation_1h_band": str(context["confirmation_1h_band"]),
        })

    rules = manifest["readiness"]
    coverage = len(records) / len(closed) if closed else None
    by_playbook = defaultdict(list)
    for row in records:
        by_playbook[row["playbook_family"]].append(row)

    playbook_reports = {}
    ready_contrasts = 0
    for family in manifest["named_playbooks"]:
        playbook_rows = by_playbook[family]
        playbook_ready = (
            len(playbook_rows) >= rules["minimum_closed_per_named_playbook"]
        )
        contrasts = {}
        for contrast in manifest["contrasts"]:
            selected = [
                row for row in playbook_rows
                if row[contrast["field"]] in contrast["selected"]
            ]
            complement = [
                row for row in playbook_rows
                if row[contrast["field"]] in contrast["complement"]
            ]
            excluded = [
                row for row in playbook_rows
                if row[contrast["field"]] in contrast["excluded"]
            ]
            selected_report = _sample(selected, rules)
            complement_report = _sample(complement, rules)
            ready = (
                playbook_ready
                and selected_report["ready"]
                and complement_report["ready"]
            )
            if ready:
                ready_contrasts += 1
            contrasts[contrast["id"]] = {
                "status": "READY_DESCRIPTIVE_COMPARISON" if ready else "WAIT_SAMPLE",
                "selected_values": contrast["selected"],
                "complement_values": contrast["complement"],
                "excluded_count": len(excluded),
                "selected": selected_report,
                "complement": complement_report,
                "descriptive_delta": ({
                    "expectancy_r": (
                        selected_report["metrics"]["expectancy_r"]
                        - complement_report["metrics"]["expectancy_r"]
                    ),
                    "max_drawdown_r": (
                        selected_report["metrics"]["max_drawdown_r"]
                        - complement_report["metrics"]["max_drawdown_r"]
                    ),
                } if ready else None),
                "promotion_authorized": False,
            }
        playbook_reports[family] = {
            "status": "READY_FOR_CONTRASTS" if playbook_ready else "WAIT_SAMPLE",
            "performance": _performance(playbook_rows),
            "cohort_buckets": {
                bucket: _performance([
                    row for row in playbook_rows if row["cohort_bucket"] == bucket
                ])
                for bucket in ("CORE_60", "EXTENSION_40")
            },
            "contrasts": contrasts,
        }

    checks = {
        "minimum_closed_forward_trades": (
            len(closed) >= rules["minimum_closed_forward_trades"]
        ),
        "minimum_metadata_coverage": (
            coverage is not None and coverage >= rules["minimum_metadata_coverage"]
        ),
        "all_named_playbooks_populated": all(
            len(by_playbook[family]) >= rules["minimum_closed_per_named_playbook"]
            for family in manifest["named_playbooks"]
        ),
        "at_least_one_ready_contrast": ready_contrasts > 0,
        "registered_cohort_only": all(
            row["cohort_bucket"] != "OUTSIDE_REGISTERED_COHORT" for row in records
        ),
    }
    ready = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": manifest["experiment_id"],
        "status": (
            "READY_FOR_DESCRIPTIVE_STRATIFIED_REVIEW"
            if ready else "COLLECTING_FORWARD_STRATIFIED_EVIDENCE"
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "closed_forward_trades": len(closed),
        "metadata_attributed_closed_trades": len(records),
        "metadata_coverage": coverage,
        "ready_contrasts": ready_contrasts,
        "playbooks": playbook_reports,
        "checks": checks,
        "strategy_decisions_changed": False,
        "feature_nomination_authorized": False,
        "promotion_authorized": False,
    }


def markdown(report: dict, manifest: dict) -> str:
    coverage = report["metadata_coverage"]
    coverage_text = "N/A" if coverage is None else f"{coverage:.2%}"
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'WAIT'}"
        for name, passed in report["checks"].items()
    )
    playbooks = "\n".join(
        f"- `{family}`: {details['status']} "
        f"({details['performance']['count']} closed)"
        for family, details in report["playbooks"].items()
    )
    return f"""# EXP-0034 - Forward Stratified Attribution

Status: **{report['status']}**

- Closed forward trades: {report['closed_forward_trades']} / {manifest['readiness']['minimum_closed_forward_trades']}
- Metadata-attributed closed trades: {report['metadata_attributed_closed_trades']}
- Metadata coverage: {coverage_text}
- Ready contrasts: {report['ready_contrasts']}
- Feature nomination authorized: **{report['feature_nomination_authorized']}**
- Promotion authorized: **{report['promotion_authorized']}**

## Playbooks

{playbooks}

## Readiness checks

{checks}

Comparisons remain playbook-specific and single-label. Deltas are hidden until
both arms pass the frozen sample-quality gates. This report changes no decision.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0034-forward-stratified-attribution/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    cohort = json.loads(
        (root / manifest["cohort_manifest"]).read_text(encoding="utf-8")
    )["selection"]
    connection = sqlite3.connect(
        f"file:{(root / manifest['journal_path']).as_posix()}?mode=ro", uri=True
    )
    try:
        report = evaluate(
            connection,
            manifest,
            core_symbols=set(cohort["nested_core_symbols"]),
            extension_symbols=set(cohort["extension_symbols"]),
        )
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
