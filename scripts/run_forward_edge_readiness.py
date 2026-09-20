"""Evaluate EXP-0032 without promoting or modifying the forward strategy."""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _rows(connection: sqlite3.Connection, table: str) -> list[dict]:
    return [dict(row) for row in connection.execute(f"SELECT * FROM {table}")]


def _table_exists(connection: sqlite3.Connection, table: str) -> bool:
    return connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone() is not None


def _performance(rows: list[dict]) -> dict:
    ordered = sorted(rows, key=lambda row: (row["observed_at"], row["trade_id"]))
    values = [float(row["net_r"]) for row in ordered if row.get("net_r") is not None]
    if not values:
        return {
            "count": 0, "net_r": None, "expectancy_r": None,
            "gross_gains_r": None, "gross_losses_r": None,
            "profit_factor": None, "max_drawdown_r": None,
        }
    gains = sum(value for value in values if value > 0)
    losses = abs(sum(value for value in values if value < 0))
    equity = peak = max_drawdown = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    return {
        "count": len(values),
        "net_r": sum(values),
        "expectancy_r": sum(values) / len(values),
        "gross_gains_r": gains,
        "gross_losses_r": losses,
        "profit_factor": gains / losses if losses else None,
        "max_drawdown_r": max_drawdown,
    }


def _profit_factor_passes(metrics: dict, threshold: float, *, inclusive: bool) -> bool:
    """Treat a positive sample with no losses as an unbounded profit factor."""
    profit_factor = metrics["profit_factor"]
    if profit_factor is None:
        return bool(metrics["gross_gains_r"] and metrics["gross_losses_r"] == 0)
    return profit_factor >= threshold if inclusive else profit_factor > threshold


def evaluate(connection: sqlite3.Connection, manifest: dict) -> dict:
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
    overall = _performance(list(closed.values()))

    events = [
        row for row in _rows(connection, "htf_shadow_events")
        if row["event_type"] == "CONFIRMED"
        and row["confirmed_signal_id"]
        and _timestamp(row["decision_time"]) >= registered_at
    ]
    confirmation_ids = {str(row["confirmed_signal_id"]) for row in events}
    quote_ids = {
        str(row["confirmation_signal_id"])
        for row in _rows(connection, "htf_shadow_quote_assessments")
        if _timestamp(row["evaluated_at"]) >= registered_at
    }
    quote_capture = (
        len(confirmation_ids & quote_ids) / len(confirmation_ids)
        if confirmation_ids else None
    )

    stress_groups = defaultdict(list)
    for row in _rows(connection, "htf_cost_stress_results"):
        if str(row["trade_id"]) in closed and row["status"] == "COMPLETE":
            stress_groups[(float(row["reference_notional"]), int(row["multiplier"]))].append({
                **row,
                "observed_at": closed[str(row["trade_id"])]["observed_at"],
            })
    minimum_closed = int(manifest["readiness"]["minimum_closed_forward_trades"])
    minimum_complete_fraction = float(
        manifest["readiness"]["minimum_complete_cost_stress_fraction"]
    )
    cost_tiers = []
    for notional in (float(value) for value in manifest["reference_notionals_usdt"]):
        multiplier_metrics = {
            multiplier: _performance(stress_groups[(notional, multiplier)])
            for multiplier in manifest["cost_multipliers"]
        }
        completeness = {
            multiplier: (
                multiplier_metrics[multiplier]["count"] / len(closed)
                if closed else None
            )
            for multiplier in manifest["cost_multipliers"]
        }
        enough = bool(closed) and all(
            value is not None and value >= minimum_complete_fraction
            for value in completeness.values()
        ) and len(closed) >= minimum_closed
        one, two, three = (
            multiplier_metrics[1], multiplier_metrics[2], multiplier_metrics[3]
        )
        passed = enough and (
            one["expectancy_r"] > 0 and _profit_factor_passes(one, 1, inclusive=False)
            and two["expectancy_r"] > 0 and _profit_factor_passes(two, 1, inclusive=False)
            and three["expectancy_r"] >= 0 and _profit_factor_passes(three, 1, inclusive=True)
        )
        cost_tiers.append({
            "reference_notional_usdt": notional,
            "complete_fraction": completeness,
            "multipliers": multiplier_metrics,
            "decision": "PASS" if passed else "WAIT" if not enough else "FAIL",
        })

    portfolio_by_trade = {
        str(row["trade_id"]): str(row["verdict"])
        for row in _rows(connection, "portfolio_risk_decisions")
    }
    portfolio_comparison = {
        verdict: _performance([
            row for trade_id, row in closed.items()
            if portfolio_by_trade.get(trade_id, "UNRECORDED") == verdict
        ])
        for verdict in ("APPROVE", "VETO", "UNRECORDED")
    }

    scheduling_comparison = []
    scheduling_groups = defaultdict(set)
    for row in _rows(connection, "execution_scheduling_decisions"):
        trade_id = str(row["trade_id"])
        if trade_id in closed:
            scheduling_groups[
                (float(row["reference_notional"]), str(row["verdict"]))
            ].add(trade_id)
    for (notional, verdict), trade_ids in sorted(scheduling_groups.items()):
        scheduling_comparison.append({
            "reference_notional_usdt": notional,
            "verdict": verdict,
            "performance": _performance([closed[item] for item in trade_ids]),
        })

    playbook_table = _table_exists(connection, "htf_strategy_metadata")
    playbook_rows = _rows(connection, "htf_strategy_metadata") if playbook_table else []
    playbook_by_confirmation = {
        str(row["confirmation_signal_id"]): str(row["playbook_family"])
        for row in playbook_rows
    }
    playbook_groups = defaultdict(list)
    attributed = 0
    for trade_id, observation in closed.items():
        confirmation_id = str(plans[trade_id]["confirmation_signal_id"])
        family = playbook_by_confirmation.get(confirmation_id)
        if family:
            attributed += 1
            playbook_groups[family].append(observation)
    playbooks = {
        family: _performance(rows) for family, rows in sorted(playbook_groups.items())
    }

    gaps = _rows(connection, "collector_data_gaps")
    unrecovered = sum(
        int(row["expected_bars"]) - int(row["recovered_bars"])
        for row in gaps if _timestamp(row["detected_at"]) >= registered_at
    )
    rules = manifest["readiness"]
    checks = {
        "minimum_closed_forward_trades": overall["count"] >= minimum_closed,
        "positive_net_expectancy": overall["expectancy_r"] is not None and overall["expectancy_r"] > rules["minimum_net_expectancy_r"],
        "profit_factor_above_one": _profit_factor_passes(
            overall, float(rules["minimum_profit_factor"]), inclusive=False
        ),
        "maximum_drawdown": overall["max_drawdown_r"] is not None and overall["max_drawdown_r"] <= rules["maximum_drawdown_r"],
        "minimum_quote_capture_rate": quote_capture is not None and quote_capture >= rules["minimum_quote_capture_rate"],
        "cost_stress_tier_passes": any(tier["decision"] == "PASS" for tier in cost_tiers),
        "no_unrecovered_closed_bars": unrecovered <= rules["maximum_unrecovered_closed_bars"],
        "complete_playbook_attribution": (
            not rules["require_complete_playbook_attribution"]
            or (bool(closed) and attributed == len(closed))
        ),
    }
    ready = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": manifest["experiment_id"],
        "status": "READY_FOR_JOINT_EDGE_REVIEW" if ready else "COLLECTING_FORWARD_EDGE_EVIDENCE",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "overall": overall,
        "confirmations": len(confirmation_ids),
        "quote_capture_rate": quote_capture,
        "unrecovered_closed_bars": unrecovered,
        "playbook_attribution": {"attributed": attributed, "closed": len(closed)},
        "playbooks": playbooks,
        "cost_stress_by_notional": cost_tiers,
        "portfolio_comparison": portfolio_comparison,
        "scheduling_comparison": scheduling_comparison,
        "thresholds": rules,
        "checks": checks,
        "edge_evidence_gate_passed": ready,
        "joint_review_required": ready,
        "edge_claim_authorized": False,
        "active_decisions_changed": False,
    }


def markdown(report: dict) -> str:
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'WAIT'}"
        for name, passed in report["checks"].items()
    )
    tiers = "\n".join(
        f"| ${tier['reference_notional_usdt']:,.0f} | {tier['decision']} |"
        for tier in report["cost_stress_by_notional"]
    )
    minimum = report["thresholds"]["minimum_closed_forward_trades"]
    return f"""# EXP-0032 - Forward Edge Readiness

Status: **{report['status']}**

- Closed forward trades: {report['overall']['count']} / {minimum}
- Net expectancy: {report['overall']['expectancy_r']}
- Profit factor: {report['overall']['profit_factor']}
- Max drawdown: {report['overall']['max_drawdown_r']}
- Quote capture: {report['quote_capture_rate']}
- Playbook attribution: {report['playbook_attribution']['attributed']} / {report['playbook_attribution']['closed']}
- Evidence gate passed: **{report['edge_evidence_gate_passed']}**
- Edge claim authorized: **{report['edge_claim_authorized']}**

## Readiness checks

{checks}

## Cost-stress tiers

| Notional | Decision |
| ---: | --- |
{tiers}

No strategy, risk, portfolio, execution, Telegram, or order decision is changed
by this report. Passing every gate opens a joint review; it does not automatically
authorize an edge claim. Distinct playbooks and notional tiers remain separate.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0032-forward-edge-readiness/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    journal_path = root / manifest["journal_path"]
    connection = sqlite3.connect(f"file:{journal_path.as_posix()}?mode=ro", uri=True)
    try:
        report = evaluate(connection, manifest)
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
