"""Audit EXP-0029 without invoking an external notification adapter."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adapters.forward_shadow_report import build_forward_shadow_report
from core.domain import NotificationPhase, OpportunityStage
from engine.strategy import TwoStageNotificationPolicy


def _forward_checkpoint(path: Path) -> dict:
    if not path.exists():
        return {"confirmations": 0, "quote_capture_rate": None, "operational_ready": False}
    connection = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        report = build_forward_shadow_report(connection)
    finally:
        connection.close()
    checkpoint = report["checkpoints"]
    return {
        "confirmations": checkpoint["confirmations"],
        "quote_capture_rate": checkpoint["quote_capture_rate"],
        "operational_ready": checkpoint["operational_ready"],
    }


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    checkpoint = _forward_checkpoint(root / manifest["journal_path"])
    policy = TwoStageNotificationPolicy(manifest["policy_version"])
    now = datetime(2026, 9, 20, 10, 30, tzinfo=timezone.utc)
    cases = (
        ("watchlist", OpportunityStage.WATCHLIST, ()),
        ("armed_duplicate", OpportunityStage.ARMED, (NotificationPhase.EARLY,)),
        ("actionable", OpportunityStage.ACTIONABLE, (NotificationPhase.EARLY,)),
        ("missed", OpportunityStage.MISSED, (NotificationPhase.EARLY,)),
        ("unannounced_expiry", OpportunityStage.EXPIRED, ()),
        ("post_terminal_reopen", OpportunityStage.ACTIONABLE, (NotificationPhase.TERMINAL,)),
    )
    decisions = []
    for name, stage, prior in cases:
        item = policy.decide(
            opportunity_id=f"audit-{name}",
            stage=stage,
            evaluated_at=now,
            prior_phases=prior,
            operational_ready=checkpoint["operational_ready"],
            telegram_mutation_enabled=False,
        )
        decisions.append({
            "case": name,
            "stage": item.stage.value,
            "phase": item.phase.value,
            "disposition": item.disposition.value,
            "reason_code": item.reason_code.value,
            "authorization": item.authorization.value,
            "entry_instruction_allowed": item.entry_instruction_allowed,
            "do_not_chase": item.do_not_chase,
        })

    checks = {
        "no_external_send": all(item["disposition"] != "SEND_EXTERNAL" for item in decisions),
        "early_has_no_entry_instruction": all(
            not item["entry_instruction_allowed"] for item in decisions if item["phase"] == "EARLY"
        ),
        "only_actionable_may_instruct_entry": all(
            not item["entry_instruction_allowed"] or item["stage"] == "ACTIONABLE"
            for item in decisions
        ),
        "missed_is_do_not_chase": next(
            item for item in decisions if item["case"] == "missed"
        )["do_not_chase"],
        "duplicate_early_suppressed": next(
            item for item in decisions if item["case"] == "armed_duplicate"
        )["disposition"] == "SUPPRESS",
        "post_terminal_reopen_suppressed": next(
            item for item in decisions if item["case"] == "post_terminal_reopen"
        )["disposition"] == "SUPPRESS",
        "telegram_mutation_disabled": True,
    }
    if not all(checks.values()):
        raise AssertionError(f"notification lifecycle audit failed: {checks}")
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "CONTRACT_READY_AWAITING_OPERATIONAL_GATE",
        "authority": manifest["authority"],
        "forward_checkpoint": checkpoint,
        "telegram_mutation_enabled": False,
        "external_messages_sent": 0,
        "decisions": decisions,
        "checks": checks,
        "strategy_or_execution_changed": False,
    }


def markdown(payload: dict) -> str:
    checkpoint = payload["forward_checkpoint"]
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'FAIL'}"
        for name, passed in payload["checks"].items()
    )
    rows = "\n".join(
        f"| {item['case']} | {item['stage']} | {item['phase']} | "
        f"{item['disposition']} | {item['reason_code']} |"
        for item in payload["decisions"]
    )
    quote = checkpoint["quote_capture_rate"]
    quote_text = "N/A" if quote is None else f"{quote:.1%}"
    return f"""# EXP-0029 - Two-Stage Notification Lifecycle

Status: **{payload['status']}**

- Forward confirmations: {checkpoint['confirmations']} / 30
- Quote capture: {quote_text} / 90%
- Operational gate ready: {checkpoint['operational_ready']}
- Telegram mutation enabled: {payload['telegram_mutation_enabled']}
- External messages sent: {payload['external_messages_sent']}

## Contract matrix

| Case | Source stage | Phase | Disposition | Reason |
| --- | --- | --- | --- | --- |
{rows}

## Invariant checks

{checks}

## Decision

The pure two-stage projection contract is ready. External delivery remains
closed until the operational checkpoint passes and Telegram mutation receives
separate explicit enablement. Strategy, risk, portfolio, execution, and the
running forward collector remain unchanged.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0029-two-stage-notification-lifecycle/manifest.json",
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
