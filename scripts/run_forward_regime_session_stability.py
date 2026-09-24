"""Run EXP-0036 forward context diagnostics without decision authority."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
from math import sqrt
from pathlib import Path
import sqlite3


UNAVAILABLE = "UNAVAILABLE"


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _rows(connection: sqlite3.Connection, table: str) -> list[dict]:
    return [dict(row) for row in connection.execute(f"SELECT * FROM {table}")]


def _latest(rows: list[dict], identity: str, timestamp: str) -> dict[str, dict]:
    result: dict[str, dict] = {}
    for row in rows:
        key = str(row[identity])
        current = result.get(key)
        if current is None or (row[timestamp], row["id"]) > (
            current[timestamp], current["id"]
        ):
            result[key] = row
    return result


def _performance(rows: list[dict]) -> dict:
    ordered = sorted(rows, key=lambda row: (row["observed_at"], row["trade_id"]))
    values = [float(row["net_r"]) for row in ordered]
    if not values:
        return {
            "count": 0,
            "net_r": None,
            "expectancy_r": None,
            "profit_factor": None,
            "max_drawdown_r": None,
            "win_rate": None,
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
    maximum_fraction = max(symbol_counts.values()) / len(ordered) if ordered else None
    checks = {
        "minimum_trades": len(ordered) >= rules["minimum_closed_per_context_arm"],
        "minimum_symbols": len(symbol_counts) >= rules["minimum_symbols_per_context_arm"],
        "maximum_single_symbol_fraction": (
            maximum_fraction is not None
            and maximum_fraction <= rules["maximum_single_symbol_fraction"]
        ),
        "minimum_first_half": split >= rules["minimum_trades_per_chronological_half"],
        "minimum_second_half": (
            len(ordered) - split >= rules["minimum_trades_per_chronological_half"]
        ),
    }
    ready = all(checks.values())
    return {
        "count": len(ordered),
        "symbols": dict(sorted(symbol_counts.items())),
        "maximum_single_symbol_fraction": maximum_fraction,
        "checks": checks,
        "ready": ready,
        "performance": _performance(ordered) if ready else None,
    }


def _utc_block(moment: datetime, blocks: list[dict]) -> str:
    hour = moment.astimezone(timezone.utc).hour
    for block in blocks:
        if int(block["start_hour"]) <= hour < int(block["end_hour"]):
            return str(block["label"])
    raise ValueError("UTC block contract does not cover every hour")


def _volatility_state(
    observations: list[dict],
    *,
    decision_time: datetime,
    lookback_hours: int,
    recent_hours: int,
) -> str:
    eligible = sorted(
        (
            row for row in observations
            if row["quality"] == "LIVE"
            and _timestamp(row["available_at"]) <= decision_time
            and _timestamp(row["observed_at"]) <= decision_time
        ),
        key=lambda row: (row["event_time"], row["id"]),
    )
    if len(eligible) < lookback_hours or recent_hours * 2 != lookback_hours:
        return UNAVAILABLE
    window = eligible[-lookback_hours:]
    event_times = [_timestamp(row["event_time"]) for row in window]
    if any(
        current - previous != timedelta(hours=1)
        for previous, current in zip(event_times, event_times[1:])
    ):
        return UNAVAILABLE
    returns = [float(row["return_fraction"]) for row in window]
    earlier = sqrt(sum(value * value for value in returns[:recent_hours]))
    recent = sqrt(sum(value * value for value in returns[recent_hours:]))
    return "EXPANDING_24H" if recent > earlier else "NON_EXPANDING_24H"


def _dimension(rows: list[dict], *, field: str, labels: list[str], rules: dict) -> dict:
    arms = {
        label: _sample([row for row in rows if row[field] == label], rules)
        for label in labels
    }
    unavailable = sum(row[field] == UNAVAILABLE for row in rows)
    ready_arms = sum(arm["ready"] for arm in arms.values())
    return {
        "status": "READY_DESCRIPTIVE_REVIEW" if ready_arms >= 2 else "WAIT_SAMPLE",
        "available_count": len(rows) - unavailable,
        "unavailable_count": unavailable,
        "ready_arms": ready_arms,
        "arms": arms,
        "promotion_authorized": False,
    }


def evaluate(connection: sqlite3.Connection, manifest: dict) -> dict:
    connection.row_factory = sqlite3.Row
    registered_at = _timestamp(manifest["registered_at"])
    plans = {
        str(row["id"]): row
        for row in _rows(connection, "htf_shadow_trade_plans")
        if _timestamp(row["opened_at"]) >= registered_at
    }
    latest_outcomes = _latest(
        [
            row for row in _rows(connection, "htf_shadow_trade_observations")
            if str(row["trade_id"]) in plans
        ],
        "trade_id",
        "observed_at",
    )
    closed = {
        trade_id: row for trade_id, row in latest_outcomes.items()
        if row["outcome"] != "OPEN" and row["net_r"] is not None
    }
    metadata = {
        str(row["confirmation_signal_id"]): row
        for row in _rows(connection, "htf_strategy_metadata")
        if row["quality"] == "LIVE"
        and row["policy_version"] == manifest["metadata_policy_version"]
        and _timestamp(row["observed_at"]) >= registered_at
    }
    l1 = _latest(
        [
            row for row in _rows(connection, "htf_l1_execution_snapshots")
            if row["policy_version"] == manifest["market_delivery_policy_version"]
        ],
        "confirmation_signal_id",
        "captured_at",
    )
    scheduling_rows = [
        row for row in _rows(connection, "execution_scheduling_decisions")
        if row["policy_version"] == manifest["scheduling_policy_version"]
    ]
    scheduling = {
        (str(row["trade_id"]), float(row["reference_notional"])): row
        for row in scheduling_rows
    }
    returns_by_symbol: dict[str, list[dict]] = defaultdict(list)
    for row in _rows(connection, "portfolio_return_observations"):
        if (
            row["cohort_id"] == manifest["return_cohort_id"]
            and row["timeframe"] == manifest["return_timeframe"]
            and row["policy_version"] == manifest["return_policy_version"]
        ):
            returns_by_symbol[str(row["symbol"])].append(row)

    contract = manifest["context_contract"]
    allowed_lag = float(contract["maximum_context_capture_lag_seconds"])
    records = []
    for trade_id, outcome in closed.items():
        plan = plans[trade_id]
        confirmation_id = str(plan["confirmation_signal_id"])
        context = metadata.get(confirmation_id)
        opened_at = _timestamp(plan["opened_at"])
        if context is None or _timestamp(context["observed_at"]) > opened_at:
            continue
        l1_row = l1.get(confirmation_id)
        spread_label = UNAVAILABLE
        if l1_row is not None:
            capture_lag = (_timestamp(l1_row["captured_at"]) - opened_at).total_seconds()
            if abs(capture_lag) <= allowed_lag:
                spread_label = (
                    "AT_OR_BELOW_2_BPS"
                    if float(l1_row["spread_bps"]) <= float(contract["spread_threshold_bps"])
                    else "ABOVE_2_BPS"
                )
        record = {
            **outcome,
            "symbol": str(plan["symbol"]),
            "playbook_family": str(context["playbook_family"]),
            "utc_block": _utc_block(opened_at, contract["utc_blocks"]),
            "spread_context": spread_label,
            "volatility_state": _volatility_state(
                returns_by_symbol[str(plan["symbol"])],
                decision_time=opened_at,
                lookback_hours=int(contract["volatility_lookback_hours"]),
                recent_hours=int(contract["volatility_recent_hours"]),
            ),
        }
        for notional in contract["depth_reference_notionals_usdt"]:
            decision = scheduling.get((trade_id, float(notional)))
            if decision is not None:
                decision_lag = (
                    _timestamp(decision["decision_at"]) - opened_at
                ).total_seconds()
                if not 0 <= decision_lag <= allowed_lag:
                    decision = None
            record[f"depth_{int(float(notional))}"] = (
                str(decision["verdict"]) if decision is not None else UNAVAILABLE
            )
        records.append(record)

    rules = manifest["readiness"]
    by_playbook: dict[str, list[dict]] = defaultdict(list)
    for row in records:
        by_playbook[row["playbook_family"]].append(row)
    dimensions = [
        ("UTC_BLOCK", "utc_block", [item["label"] for item in contract["utc_blocks"]]),
        ("SPREAD_CONTEXT", "spread_context", contract["spread_labels"]),
        ("VOLATILITY_STATE", "volatility_state", contract["volatility_labels"]),
    ]
    dimensions.extend(
        (
            f"DEPTH_ROUTE_{int(float(notional))}_USDT",
            f"depth_{int(float(notional))}",
            contract["depth_labels"],
        )
        for notional in contract["depth_reference_notionals_usdt"]
    )

    playbook_reports = {}
    ready_dimensions = 0
    for family in manifest["named_playbooks"]:
        rows = by_playbook[family]
        reports = {
            name: _dimension(rows, field=field, labels=list(labels), rules=rules)
            for name, field, labels in dimensions
        }
        if len(rows) >= rules["minimum_closed_per_named_playbook"]:
            ready_dimensions += sum(
                item["status"] == "READY_DESCRIPTIVE_REVIEW"
                for item in reports.values()
            )
        playbook_reports[family] = {
            "status": (
                "READY_FOR_CONTEXT_DIAGNOSTICS"
                if len(rows) >= rules["minimum_closed_per_named_playbook"]
                else "WAIT_SAMPLE"
            ),
            "closed_trades": len(rows),
            "dimensions": reports,
        }

    def coverage(field: str) -> float | None:
        return (
            sum(row[field] != UNAVAILABLE for row in records) / len(records)
            if records else None
        )

    coverages = {
        "metadata": len(records) / len(closed) if closed else None,
        "utc_block": coverage("utc_block"),
        "spread": coverage("spread_context"),
        "volatility": coverage("volatility_state"),
    }
    for notional in contract["depth_reference_notionals_usdt"]:
        coverages[f"depth_{int(float(notional))}_usdt"] = coverage(
            f"depth_{int(float(notional))}"
        )
    checks = {
        "minimum_closed_forward_trades": len(closed) >= rules["minimum_closed_forward_trades"],
        "minimum_metadata_coverage": (
            coverages["metadata"] is not None
            and coverages["metadata"] >= rules["minimum_context_coverage"]
        ),
        "minimum_context_coverage": all(
            value is not None and value >= rules["minimum_context_coverage"]
            for name, value in coverages.items() if name != "metadata"
        ),
        "all_named_playbooks_populated": all(
            len(by_playbook[family]) >= rules["minimum_closed_per_named_playbook"]
            for family in manifest["named_playbooks"]
        ),
        "at_least_one_ready_dimension": ready_dimensions > 0,
    }
    ready = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": manifest["experiment_id"],
        "status": (
            "READY_FOR_DESCRIPTIVE_CONTEXT_REVIEW"
            if ready else "COLLECTING_FORWARD_CONTEXT_EVIDENCE"
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "closed_forward_trades": len(closed),
        "context_attributed_closed_trades": len(records),
        "coverage": coverages,
        "ready_dimensions": ready_dimensions,
        "playbooks": playbook_reports,
        "checks": checks,
        "strategy_decisions_changed": False,
        "regime_veto_authorized": False,
        "feature_nomination_authorized": False,
        "promotion_authorized": False,
    }


def markdown(report: dict, manifest: dict) -> str:
    coverage = "\n".join(
        f"- `{name}`: {'N/A' if value is None else f'{value:.2%}'}"
        for name, value in report["coverage"].items()
    )
    playbooks = "\n".join(
        f"- `{family}`: {details['status']} ({details['closed_trades']} closed)"
        for family, details in report["playbooks"].items()
    )
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'WAIT'}"
        for name, passed in report["checks"].items()
    )
    return f"""# EXP-0036 - Forward Regime and Session Stability

Status: **{report['status']}**

- Closed forward trades: {report['closed_forward_trades']} / {manifest['readiness']['minimum_closed_forward_trades']}
- Context-attributed closed trades: {report['context_attributed_closed_trades']}
- Ready playbook/dimensions: {report['ready_dimensions']}
- Regime veto authorized: **{report['regime_veto_authorized']}**
- Promotion authorized: **{report['promotion_authorized']}**

## Context coverage

{coverage}

## Playbooks

{playbooks}

## Readiness checks

{checks}

UTC block, spread, capacity-specific depth route, and causal 24-hour volatility
change remain observation-only diagnostics. Arm performance is hidden until
the frozen sample-quality gates pass. This report changes no decision.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0036-forward-regime-session-stability/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    connection = sqlite3.connect(
        f"file:{(root / manifest['journal_path']).as_posix()}?mode=ro", uri=True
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
