"""Read-only projection of the persisted derivatives readiness checkpoint."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


READINESS_POLICY = "configs/operations/derivatives_sidecar_readiness_v1.json"
SUPERVISOR_POLICY = "configs/operations/derivatives_sidecar_supervisor_v1.json"
BLIND_PREFLIGHT_CONTRACT = "docs/DERIVATIVE_CROWDING_BLIND_PREFLIGHT_V1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _progress(observed: int | float, required: int | float) -> dict[str, Any]:
    return {
        "observed": observed,
        "required": required,
        "progress": min(float(observed) / float(required), 1.0) if required else 0.0,
        "ready": observed >= required,
    }


def read_derivatives_readiness_status(
    root: Path, *, now: datetime
) -> dict[str, Any]:
    """Read the last supervisor-produced checkpoint; never rebuild it on request."""
    try:
        policy = _json(root / READINESS_POLICY)
        supervisor_policy = _json(root / SUPERVISOR_POLICY)
        contract = _json(root / BLIND_PREFLIGHT_CONTRACT)
        if policy.get("authority") != "READ_ONLY_OBSERVATION_AUDIT":
            raise ValueError("unsafe readiness policy authority")
        if supervisor_policy.get("authority") != "OBSERVATION_ONLY":
            raise ValueError("unsafe supervisor authority")
        if supervisor_policy.get("readiness_config") != READINESS_POLICY:
            raise ValueError("supervisor readiness policy mismatch")
        for field in (
            "strategy_decisions",
            "telegram_mutation",
            "paper_orders",
            "real_order_submission",
            "annotation_authorized",
        ):
            if policy.get(field) is not False:
                raise ValueError(f"unsafe readiness policy field: {field}")

        report = _json(root / policy["report_path"])
        if (
            report.get("schema_version") != 1
            or report.get("policy_version") != policy.get("policy_version")
        ):
            raise ValueError("readiness report contract mismatch")
        generated_at = datetime.fromisoformat(
            str(report["generated_at"]).replace("Z", "+00:00")
        )
        if generated_at.tzinfo is None:
            raise ValueError("readiness timestamp must be timezone-aware")
        age_seconds = max(
            0.0,
            (now.astimezone(timezone.utc) - generated_at.astimezone(timezone.utc))
            .total_seconds(),
        )
        maximum_age_seconds = int(
            supervisor_policy["readiness_attestation_interval_seconds"]
        ) + 3 * int(supervisor_policy["heartbeat_interval_seconds"])
        authority = report["authority"]
        if (
            authority.get("mode") != "READ_ONLY_OBSERVATION_AUDIT"
            or any(
                authority.get(field) is not False
                for field in (
                    "strategy_decisions",
                    "telegram_mutation",
                    "paper_orders",
                    "real_order_submission",
                    "annotation_authorized",
                )
            )
        ):
            raise ValueError("readiness report crosses the read-only boundary")

        continuity = report["continuity"]
        operations = report["operations"]
        backup = operations["backup"]
        volume_required = int(
            contract["readiness_lock"]
            ["all_eligible_symbols_require_volume_bars_per_candidate"]
        )
        return {
            "status": report["status"],
            "health_ok": bool(report["health_ok"]),
            "fresh": age_seconds <= maximum_age_seconds,
            "generated_at": report["generated_at"],
            "age_seconds": age_seconds,
            "maximum_age_seconds": maximum_age_seconds,
            "complete_panels": {
                "observed": int(continuity["complete_panel_count"]),
                "expected": int(continuity["expected_panel_count"]),
                "missing": int(continuity["missing_or_invalid_panel_count"]),
            },
            "live_24h": _progress(
                int(continuity["live_contiguous_suffix_panel_count"]),
                int(policy["attestation_24h_required_panels"]),
            ),
            "oi_30d": _progress(
                int(continuity["contiguous_prefix_panel_count"]),
                int(policy["warmup_30d_required_panels"]),
            ),
            "volume": _progress(
                int(backup["minimum_candidate_volume_bars"]), volume_required
            ),
            "funding": _progress(
                int(report["funding_warmup"]["minimum_observed_per_eligible_symbol"]),
                int(policy["funding_required_per_symbol"]),
            ),
            "operations": {
                "unresolved_gap_count": int(operations["unresolved_gap_count"]),
                "database_quick_check": operations["database_quick_check"],
                "supervisor_status": operations["supervisor"]["status"],
                "sidecar_status": operations["sidecar"]["status"],
                "backup_status": backup["status"],
                "backup_verified": bool(backup["verified"]),
                "backup_generated_at": backup["generated_at"],
            },
            "authority": "READ_ONLY_OBSERVATION_AUDIT",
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
            "health_ok": False,
            "fresh": False,
            "error": f"{type(exc).__name__}: {str(exc)[:240]}",
            "annotation_authorized": False,
            "order_authority": False,
            "changes_trading_decisions": False,
        }
