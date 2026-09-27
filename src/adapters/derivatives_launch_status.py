"""Read-only projection of the latest sealed derivatives launch dry run."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


DERIVATIVES_LAUNCH_POLICY = "docs/DERIVATIVE_CROWDING_LAUNCH_MANIFEST_V1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_sealed_launch_status(root: Path, *, now: datetime) -> dict[str, Any]:
    """Read the persisted dry-run result without re-evaluating or authorizing it."""
    try:
        policy = _json(root / DERIVATIVES_LAUNCH_POLICY)
        if policy.get("authority") != "READ_ONLY_DRY_RUN_NO_LAUNCH_AUTHORITY":
            raise ValueError("unsafe launch policy authority")
        report_path = root / policy["paths"]["latest_dry_run_report"]
        report = _json(report_path)
        generated_at = datetime.fromisoformat(
            str(report["generated_at"]).replace("Z", "+00:00")
        )
        if generated_at.tzinfo is None:
            raise ValueError("launch report timestamp must be timezone-aware")
        age_seconds = max(
            0.0,
            (now.astimezone(timezone.utc) - generated_at.astimezone(timezone.utc))
            .total_seconds(),
        )
        maximum_age_seconds = int(
            policy["freshness"]["maximum_checkpoint_age_seconds"]
        )
        status = report.get("status")
        if status not in {policy["blocked_status"], policy["ready_status"]}:
            raise ValueError("unexpected launch report status")
        boundary_fields = (
            "annotation_loader_invoked",
            "annotation_rows_read",
            "outcomes_read",
            "annotation_authorized",
            "runtime_changed",
            "order_authority",
        )
        if any(report.get(field) is not False for field in boundary_fields):
            raise ValueError("launch report crosses the read-only boundary")
        blockers = report.get("blockers")
        if not isinstance(blockers, list):
            raise ValueError("launch report blockers must be a list")
        return {
            "status": status,
            "fresh": age_seconds <= maximum_age_seconds,
            "generated_at": report["generated_at"],
            "age_seconds": age_seconds,
            "maximum_age_seconds": maximum_age_seconds,
            "blocker_codes": [
                str(item["code"])
                for item in blockers
                if isinstance(item, dict) and item.get("code")
            ],
            "planned_input": report.get("planned_input", {}),
            "annotation_authorized": False,
            "order_authority": False,
            "changes_trading_decisions": False,
        }
    except (
        FileNotFoundError,
        OSError,
        KeyError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
    ) as exc:
        return {
            "status": "REPORT_MISSING_OR_INVALID",
            "fresh": False,
            "error": f"{type(exc).__name__}: {str(exc)[:240]}",
            "blocker_codes": [],
            "annotation_authorized": False,
            "order_authority": False,
            "changes_trading_decisions": False,
        }
