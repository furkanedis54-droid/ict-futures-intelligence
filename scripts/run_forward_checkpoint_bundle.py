"""Build one read-only status bundle for every active forward evidence gate."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_forward_edge_readiness import evaluate as evaluate_edge
from scripts.run_forward_stratified_attribution import evaluate as evaluate_attribution
from scripts.run_portfolio_dependence_readiness import run as evaluate_dependence
from scripts.run_research_trial_ledger import evaluate as evaluate_trial_ledger
from scripts.run_strategy_metadata_checkpoint import evaluate as evaluate_metadata
from scripts.run_twap_necessity_gate import evaluate as evaluate_twap
from adapters.forward_shadow_report import build_forward_shadow_report


MANIFESTS = {
    "EXP-0028": "experiments/EXP-0028-portfolio-dependence-readiness/manifest.json",
    "EXP-0028B": "experiments/EXP-0028B-portfolio-dependence-readiness-100/manifest.json",
    "EXP-0030": "experiments/EXP-0030-twap-necessity-gate/manifest.json",
    "EXP-0032": "experiments/EXP-0032-forward-edge-readiness/manifest.json",
    "EXP-0033": "experiments/EXP-0033-forward-strategy-metadata/manifest.json",
    "EXP-0034": "experiments/EXP-0034-forward-stratified-attribution/manifest.json",
    "EXP-0035": "experiments/EXP-0035-research-trial-ledger/manifest.json",
}
SUPERVISOR_CONFIG = "configs/operations/forward_shadow_supervisor_v1.json"


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def supervisor_heartbeat(root: Path, *, now: datetime) -> dict:
    config_path = root / SUPERVISOR_CONFIG
    if not config_path.exists():
        return {"status": "CONFIG_MISSING", "fresh": False}
    config = _json(config_path)
    heartbeat_path = root / config["heartbeat_path"]
    maximum_age_seconds = int(config["heartbeat_interval_seconds"]) * 3
    if not heartbeat_path.exists():
        return {
            "status": "HEARTBEAT_MISSING",
            "fresh": False,
            "maximum_age_seconds": maximum_age_seconds,
        }
    try:
        heartbeat = _json(heartbeat_path)
        generated_at = datetime.fromisoformat(
            str(heartbeat["generated_at"]).replace("Z", "+00:00")
        )
        age_seconds = max(0.0, (now - generated_at).total_seconds())
        fresh = (
            age_seconds <= maximum_age_seconds
            and bool(heartbeat.get("collector_running"))
            and heartbeat.get("authority") == "OBSERVATION_ONLY"
            and heartbeat.get("real_order_submission") is False
        )
        return {
            "status": "FRESH" if fresh else "STALE_OR_STOPPED",
            "fresh": fresh,
            "heartbeat_path": str(heartbeat_path.relative_to(root)),
            "generated_at": heartbeat["generated_at"],
            "age_seconds": age_seconds,
            "maximum_age_seconds": maximum_age_seconds,
            "supervisor_pid": heartbeat.get("supervisor_pid"),
            "collector_pid": heartbeat.get("collector_pid"),
            "restart_count": heartbeat.get("restart_count"),
            "action": heartbeat.get("action"),
        }
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {
            "status": "HEARTBEAT_INVALID",
            "fresh": False,
            "error": f"{type(exc).__name__}: {exc}",
            "maximum_age_seconds": maximum_age_seconds,
        }


def summarize(reports: dict[str, dict], *, generated_at: str) -> dict:
    """Reduce detailed reports without inventing one combined promotion gate."""
    operational = reports["OPERATIONAL"]
    gates = {
        experiment_id: {
            "status": reports[experiment_id]["status"],
            "ready": reports[experiment_id]["status"].startswith("READY_"),
        }
        for experiment_id in MANIFESTS
    }
    gates["EXP-0035"]["ready"] = (
        reports["EXP-0035"]["status"]
        == "SELECTION_RISK_ACCOUNTING_READY_PBO_DEFERRED"
    )
    freshness = {
        "core_60": reports["EXP-0028"]["operational_freshness"],
        "cohort_100": reports["EXP-0028B"]["operational_freshness"],
    }
    panels_fresh = all(
        item["status"] == "FRESH" for item in freshness.values()
    )
    supervisor = reports["SUPERVISOR"]
    collector_fresh = panels_fresh and bool(supervisor["fresh"])
    return {
        "schema_version": 1,
        "mode": "READ_ONLY_FORWARD_MONITOR",
        "generated_at": generated_at,
        "overall_status": (
            "OPERATIONAL_ATTENTION_REQUIRED"
            if not collector_fresh else "FORWARD_REVIEW_GATES_READY"
            if operational["checkpoints"]["operational_ready"]
            and all(item["ready"] for item in gates.values())
            else "COLLECTING_FORWARD_EVIDENCE"
        ),
        "operational": {
            "funnel": operational["funnel"],
            "capture": operational["capture"],
            "data_quality": {
                "issue_count": operational["data_quality"]["issue_count"],
                "issues": operational["data_quality"]["issues"],
                "gap_summary": operational["data_quality"]["gap_summary"],
            },
            "checkpoints": operational["checkpoints"],
        },
        "gates": gates,
        "evidence": {
            "core_60_panel_hours": reports["EXP-0028"]["complete_panel_hours"],
            "cohort_100_panel_hours": reports["EXP-0028B"]["complete_panel_hours"],
            "cohort_100_panel_coverage": reports["EXP-0028B"]["panel_coverage"],
            "genuine_confirmations": reports["EXP-0030"]["genuine_confirmations"],
            "closed_forward_trades": reports["EXP-0032"]["overall"]["count"],
            "live_metadata_capture_rate": reports["EXP-0033"][
                "live_metadata_capture_rate"
            ],
            "ready_stratified_contrasts": reports["EXP-0034"]["ready_contrasts"],
        },
        "collector_health": {
            "fresh": collector_fresh,
            "panels_fresh": panels_fresh,
            "panels": freshness,
            "supervisor": supervisor,
            "changes_trading_decisions": False,
        },
        "authority": {
            "strategy_decisions_changed": False,
            "portfolio_policy_changed": False,
            "twap_implemented": False,
            "feature_nomination_authorized": False,
            "edge_claim_authorized": False,
            "live_order_authorized": False,
        },
    }


def collect(root: Path, *, generated_at: str | None = None) -> dict:
    manifests = {
        experiment_id: _json(root / relative_path)
        for experiment_id, relative_path in MANIFESTS.items()
    }
    journal_path = root / manifests["EXP-0032"]["journal_path"]
    evaluated_at = (
        datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
        if generated_at else datetime.now(timezone.utc)
    )
    connection = sqlite3.connect(f"file:{journal_path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        cohort = _json(root / manifests["EXP-0034"]["cohort_manifest"])["selection"]
        reports = {
            "OPERATIONAL": build_forward_shadow_report(connection),
            "EXP-0028": evaluate_dependence(
                root, root / MANIFESTS["EXP-0028"], now=evaluated_at
            ),
            "EXP-0028B": evaluate_dependence(
                root, root / MANIFESTS["EXP-0028B"], now=evaluated_at
            ),
            "EXP-0030": evaluate_twap(connection, manifests["EXP-0030"]),
            "EXP-0032": evaluate_edge(connection, manifests["EXP-0032"]),
            "EXP-0033": evaluate_metadata(connection, manifests["EXP-0033"]),
            "EXP-0034": evaluate_attribution(
                connection,
                manifests["EXP-0034"],
                core_symbols=set(cohort["nested_core_symbols"]),
                extension_symbols=set(cohort["extension_symbols"]),
            ),
        }
    finally:
        connection.close()

    ledger_manifest = manifests["EXP-0035"]
    ledger = _json(root / ledger_manifest["ledger_path"])
    manifest_ids = {
        str(_json(path)["experiment_id"])
        for path in (root / "experiments").glob("*/manifest.json")
    }
    reports["EXP-0035"] = evaluate_trial_ledger(manifest_ids, ledger)
    reports["SUPERVISOR"] = supervisor_heartbeat(root, now=evaluated_at)
    return summarize(
        reports,
        generated_at=evaluated_at.isoformat(),
    )


def markdown(report: dict) -> str:
    gate_rows = "\n".join(
        f"| `{experiment_id}` | {item['status']} | "
        f"{'READY' if item['ready'] else 'WAIT'} |"
        for experiment_id, item in report["gates"].items()
    )
    evidence = report["evidence"]
    health = report["collector_health"]
    checkpoints = report["operational"]["checkpoints"]
    return f"""# Forward Checkpoint Bundle

Status: **{report['overall_status']}**

- Genuine confirmations: {evidence['genuine_confirmations']} / {checkpoints['operational_confirmation_target']}
- Closed forward trades: {evidence['closed_forward_trades']} / {checkpoints['edge_closed_trade_target']}
- Complete core-60 panel hours: {evidence['core_60_panel_hours']}
- Complete 100-symbol panel hours: {evidence['cohort_100_panel_hours']}
- 100-symbol panel coverage: {evidence['cohort_100_panel_coverage']:.1%}
- Collector freshness: {'FRESH' if health['fresh'] else 'ATTENTION REQUIRED'}
- Core-60 complete-panel age: {health['panels']['core_60']['latest_complete_age_hours']}
- 100-symbol complete-panel age: {health['panels']['cohort_100']['latest_complete_age_hours']}

| Gate | Status | State |
| --- | --- | --- |
{gate_rows}

This bundle is read-only. It does not combine the gates into an edge claim and
cannot change strategy, risk, portfolio, execution, Telegram, or order state.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default="artifacts/forward-checkpoints")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    report = collect(root)
    output_dir = root / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_dir / "report.md").write_text(markdown(report), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
