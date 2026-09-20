"""Evaluate the preregistered TWAP evidence gate without execution authority."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3


TERMINAL_PAPER_STATUSES = {"FILLED", "CANCELED", "REJECTED", "EXPIRED"}
VERDICTS = ("DIRECT_MARKET", "TWAP_CANDIDATE", "VETO_INSUFFICIENT_DEPTH")


def _timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _rows(connection: sqlite3.Connection, table: str) -> list[dict]:
    return [dict(row) for row in connection.execute(f"SELECT * FROM {table}")]


def _rate(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def evaluate(connection: sqlite3.Connection, manifest: dict) -> dict:
    """Build a deterministic point-in-time decision report from journal facts."""
    connection.row_factory = sqlite3.Row
    registered_at = _timestamp(manifest["registered_at"])
    confirmation_events = {
        str(row["confirmed_signal_id"])
        for row in _rows(connection, "htf_shadow_events")
        if row["event_type"] == "CONFIRMED"
        and row["confirmed_signal_id"]
        and _timestamp(row["decision_time"]) >= registered_at
    }
    quote_ids = {
        str(row["confirmation_signal_id"])
        for row in _rows(connection, "htf_shadow_quote_assessments")
        if _timestamp(row["evaluated_at"]) >= registered_at
    }
    # Recovery replay never schedules a quote. Requiring a post-registration
    # quote therefore keeps recovered lifecycle events out of execution evidence.
    confirmations = confirmation_events & quote_ids
    depth_ids = {
        str(row["confirmation_signal_id"])
        for row in _rows(connection, "htf_depth_execution_snapshots")
        if _timestamp(row["captured_at"]) >= registered_at
    }
    scheduling = [
        row for row in _rows(connection, "execution_scheduling_decisions")
        if _timestamp(row["decision_at"]) >= registered_at
        and row["policy_version"] == manifest["scheduling_policy_version"]
    ]
    paper = [
        row for row in _rows(connection, "paper_order_events")
        if _timestamp(row["event_at"]) >= registered_at
        and row["policy_version"] == manifest["paper_policy_version"]
    ]

    latest_paper: dict[str, dict] = {}
    partial_orders: set[str] = set()
    for row in paper:
        order_id = str(row["order_id"])
        if row["status"] == "PARTIALLY_FILLED":
            partial_orders.add(order_id)
        current = latest_paper.get(order_id)
        if current is None or int(row["sequence"]) > int(current["sequence"]):
            latest_paper[order_id] = row
    terminal_orders = {
        order_id for order_id, row in latest_paper.items()
        if row["status"] in TERMINAL_PAPER_STATUSES
    }

    configured_notionals = tuple(float(value) for value in manifest["reference_notionals_usdt"])
    by_notional: dict[float, Counter] = defaultdict(Counter)
    for row in scheduling:
        by_notional[float(row["reference_notional"])][str(row["verdict"])] += 1
    thresholds = manifest["tier_decision_thresholds"]
    minimum_decisions = int(manifest["readiness"]["minimum_decisions_per_notional"])
    tiers = []
    for notional in configured_notionals:
        counts = by_notional[notional]
        total = sum(counts.values())
        rates = {verdict: _rate(counts[verdict], total) for verdict in VERDICTS}
        if total < minimum_decisions:
            decision = "WAIT_EVIDENCE"
        elif rates["VETO_INSUFFICIENT_DEPTH"] >= thresholds["minimum_depth_veto_rate"]:
            decision = "REJECT_TWAP_DEPTH_CAPACITY_INSUFFICIENT"
        elif rates["TWAP_CANDIDATE"] >= thresholds["minimum_twap_candidate_rate"]:
            decision = "NOMINATE_PAPER_TWAP_ABLATION"
        elif rates["DIRECT_MARKET"] >= thresholds["minimum_direct_market_rate_to_reject_twap"]:
            decision = "REJECT_TWAP_KEEP_DIRECT_MARKET"
        else:
            decision = "INCONCLUSIVE_CONTINUE_COLLECTION"
        tiers.append({
            "reference_notional_usdt": notional,
            "decisions": total,
            "counts": {verdict: counts[verdict] for verdict in VERDICTS},
            "rates": rates,
            "decision": decision,
        })

    scheduling_confirmation_ids = {
        str(row["confirmation_signal_id"]) for row in scheduling
    }
    orphan_count = len(scheduling_confirmation_ids - confirmations)
    depth_capture_rate = _rate(len(confirmations & depth_ids), len(confirmations))
    paper_terminal_coverage = _rate(len(terminal_orders), len(latest_paper))
    rules = manifest["readiness"]
    checks = {
        "minimum_genuine_confirmations": len(confirmations) >= rules["minimum_genuine_confirmations"],
        "minimum_depth_capture_rate": depth_capture_rate is not None and depth_capture_rate >= rules["minimum_depth_capture_rate"],
        "minimum_decisions_per_notional": all(tier["decisions"] >= minimum_decisions for tier in tiers),
        "minimum_paper_terminal_coverage": paper_terminal_coverage is not None and paper_terminal_coverage >= rules["minimum_paper_terminal_coverage"],
        "maximum_orphan_scheduling_decisions": orphan_count <= rules["maximum_orphan_scheduling_decisions"],
    }
    ready = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": manifest["experiment_id"],
        "status": "READY_FOR_TIER_DECISION" if ready else "COLLECTING_FORWARD_EXECUTION_EVIDENCE",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "authority": "OBSERVATION_ONLY",
        "genuine_confirmations": len(confirmations),
        "depth_capture": {
            "captured": len(confirmations & depth_ids),
            "eligible": len(confirmations),
            "rate": depth_capture_rate,
        },
        "paper": {
            "orders": len(latest_paper),
            "terminal_orders": len(terminal_orders),
            "terminal_coverage": paper_terminal_coverage,
            "partial_fill_orders": len(partial_orders),
            "final_status_counts": dict(sorted(Counter(
                str(row["status"]) for row in latest_paper.values()
            ).items())),
        },
        "orphan_scheduling_decisions": orphan_count,
        "checks": checks,
        "tiers": tiers,
        "twap_implemented": False,
        "active_decisions_changed": False,
    }


def markdown(report: dict) -> str:
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'WAIT'}"
        for name, passed in report["checks"].items()
    )
    tiers = "\n".join(
        "| ${:,.0f} | {} | {} | {} | {} | {} |".format(
            tier["reference_notional_usdt"], tier["decisions"],
            tier["counts"]["DIRECT_MARKET"], tier["counts"]["TWAP_CANDIDATE"],
            tier["counts"]["VETO_INSUFFICIENT_DEPTH"], tier["decision"],
        ) for tier in report["tiers"]
    )
    terminal_coverage = report["paper"]["terminal_coverage"]
    terminal_coverage_text = (
        "N/A" if terminal_coverage is None else f"{terminal_coverage:.1%}"
    )
    return f"""# EXP-0030 - TWAP Necessity Gate

Status: **{report['status']}**

- Genuine forward confirmations: {report['genuine_confirmations']}
- Depth capture: {report['depth_capture']['captured']} / {report['depth_capture']['eligible']}
- Paper terminal coverage: {terminal_coverage_text}
- Orphan scheduling decisions: {report['orphan_scheduling_decisions']}
- TWAP implemented: **No**

## Readiness checks

{checks}

## Notional-specific evidence

| Notional | Decisions | Direct | TWAP candidate | Depth veto | Decision |
| ---: | ---: | ---: | ---: | ---: | --- |
{tiers}

The tiers are never pooled. Insufficient depth cannot be interpreted as TWAP-
fillable liquidity. This report has no strategy, portfolio, Telegram, paper-
slicing, or real-order authority.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0030-twap-necessity-gate/manifest.json",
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
    output_dir = manifest_path.parent
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_dir / "report.md").write_text(markdown(report), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
