"""Read-only projection of the persisted derivatives readiness checkpoint."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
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


def _backlog_trend(
    path: Path, *, live_required_panels: int, interval_seconds: int
) -> dict[str, Any]:
    if live_required_panels <= 0 or interval_seconds <= 0:
        raise ValueError("derivatives live projection policy is invalid")
    if not path.exists():
        return {
            "status": "INSUFFICIENT_HISTORY",
            "sample_count": 0,
            "estimate_is_not_readiness_guarantee": True,
        }
    rows: list[tuple[datetime, dict[str, int]]] = []
    previous_at = None
    previous_counters = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (
            row.get("schema_version") != 1
            or row.get("authority") != "READ_ONLY_OBSERVATION_AUDIT"
            or row.get("changes_trading_decisions") is not False
            or row.get("real_order_submission") is not False
        ):
            raise ValueError("unsafe derivatives trend history")
        observed_at = datetime.fromisoformat(
            str(row["generated_at"]).replace("Z", "+00:00")
        ).astimezone(timezone.utc)
        counters = {
            name: int(row[name])
            for name in (
                "expected_panel_count",
                "complete_panel_count",
                "missing_or_invalid_panel_count",
                "contiguous_prefix_panel_count",
                "live_contiguous_suffix_panel_count",
                "minimum_funding_count",
            )
        }
        if (
            any(value < 0 for value in counters.values())
            or counters["complete_panel_count"]
            + counters["missing_or_invalid_panel_count"]
            != counters["expected_panel_count"]
            or counters["contiguous_prefix_panel_count"]
            > counters["complete_panel_count"]
            or counters["live_contiguous_suffix_panel_count"]
            > counters["complete_panel_count"]
            or (
                previous_counters is not None
                and any(
                    counters[name] < previous_counters[name]
                    for name in (
                        "expected_panel_count",
                        "complete_panel_count",
                        "contiguous_prefix_panel_count",
                        "minimum_funding_count",
                    )
                )
            )
            or (previous_at is not None and observed_at <= previous_at)
        ):
            raise ValueError("derivatives trend history is unordered or invalid")
        rows.append((observed_at, counters))
        previous_at = observed_at
        previous_counters = counters
    if not rows:
        return {
            "status": "INSUFFICIENT_HISTORY",
            "sample_count": 0,
            "estimate_is_not_readiness_guarantee": True,
        }
    cutoff = rows[-1][0] - timedelta(hours=24)
    recent = [row for row in rows if row[0] >= cutoff]
    latest = recent[-1][1]
    if len(recent) < 2:
        return {
            "status": "INSUFFICIENT_HISTORY",
            "sample_count": len(recent),
            "latest_missing_panel_count": latest["missing_or_invalid_panel_count"],
            "estimate_is_not_readiness_guarantee": True,
        }
    elapsed_hours = (recent[-1][0] - recent[0][0]).total_seconds() / 3600.0
    if elapsed_hours < 0.25:
        return {
            "status": "INSUFFICIENT_HISTORY",
            "sample_count": len(recent),
            "window_hours": elapsed_hours,
            "latest_missing_panel_count": latest["missing_or_invalid_panel_count"],
            "minimum_window_hours": 0.25,
            "estimate_is_not_readiness_guarantee": True,
        }
    first = recent[0][1]
    live_reset_indexes = [
        index
        for index in range(1, len(recent))
        if recent[index][1]["live_contiguous_suffix_panel_count"]
        < recent[index - 1][1]["live_contiguous_suffix_panel_count"]
    ]
    live_segment_start = live_reset_indexes[-1] if live_reset_indexes else 0
    live_segment = recent[live_segment_start:]
    live_segment_first = live_segment[0][1]["live_contiguous_suffix_panel_count"]
    live_segment_latest = live_segment[-1][1]["live_contiguous_suffix_panel_count"]
    live_segment_delta = live_segment_latest - live_segment_first
    live_segment_expected_delta = (
        live_segment[-1][1]["expected_panel_count"]
        - live_segment[0][1]["expected_panel_count"]
    )
    live_segment_pace_deficit = live_segment_expected_delta - live_segment_delta
    remaining_live_panels = max(0, live_required_panels - live_segment_latest)
    projected_live_gate_at = live_segment[-1][0] + timedelta(
        seconds=remaining_live_panels * interval_seconds
    )
    if len(live_segment) < 2:
        live_segment_status = "INSUFFICIENT_HISTORY"
        live_segment_pace_status = "INSUFFICIENT_HISTORY"
    elif live_segment_delta > 0:
        live_segment_status = "GROWING"
        if live_segment_pace_deficit == 0:
            live_segment_pace_status = "MATCHED"
        elif live_segment_pace_deficit > 0:
            live_segment_pace_status = "LAGGING"
        else:
            live_segment_pace_status = "RECOVERY_ASSISTED"
    elif live_segment_delta == 0:
        live_segment_status = "FLAT"
        live_segment_pace_status = (
            "MATCHED" if live_segment_expected_delta == 0 else "LAGGING"
        )
    else:
        raise ValueError("derivatives live suffix segment regressed")
    net_change = (
        latest["missing_or_invalid_panel_count"]
        - first["missing_or_invalid_panel_count"]
    )
    burn_rate = -net_change / elapsed_hours
    eta_hours = (
        latest["missing_or_invalid_panel_count"] / burn_rate
        if burn_rate > 0
        else None
    )
    status = "SHRINKING" if net_change < 0 else "GROWING" if net_change > 0 else "FLAT"
    return {
        "status": status,
        "sample_count": len(recent),
        "window_hours": elapsed_hours,
        "first_missing_panel_count": first["missing_or_invalid_panel_count"],
        "latest_missing_panel_count": latest["missing_or_invalid_panel_count"],
        "net_missing_panel_change": net_change,
        "net_backlog_burn_panels_per_hour": burn_rate,
        "linear_zero_backlog_eta_hours": eta_hours,
        "counter_deltas": {
            name: latest[name] - first[name]
            for name in (
                "expected_panel_count",
                "complete_panel_count",
                "contiguous_prefix_panel_count",
                "live_contiguous_suffix_panel_count",
                "minimum_funding_count",
            )
        },
        "live_suffix_segment": {
            "status": live_segment_status,
            "reset_count": len(live_reset_indexes),
            "sample_count": len(live_segment),
            "started_at": live_segment[0][0].isoformat(),
            "window_hours": (
                live_segment[-1][0] - live_segment[0][0]
            ).total_seconds() / 3600.0,
            "first_panel_count": live_segment_first,
            "latest_panel_count": live_segment_latest,
            "panel_delta": live_segment_delta,
            "pace": {
                "status": live_segment_pace_status,
                "expected_new_panel_count": live_segment_expected_delta,
                "observed_live_suffix_growth": live_segment_delta,
                "panel_deficit": live_segment_pace_deficit,
            },
            "minimum_span_projection": {
                "required_panel_count": live_required_panels,
                "remaining_panel_count": remaining_live_panels,
                "interval_seconds": interval_seconds,
                "projected_at_perfect_future_pace": (
                    projected_live_gate_at.isoformat()
                ),
                "projection_is_not_readiness_guarantee": True,
                "does_not_cover_oi_volume_or_funding_gates": True,
            },
            "genuine_24h_requirement_unchanged": True,
        },
        "estimate_is_not_readiness_guarantee": True,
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
        trend = _backlog_trend(
            root / policy["trend_history_path"],
            live_required_panels=int(policy["attestation_24h_required_panels"]),
            interval_seconds=int(policy["interval_seconds"]),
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
            "continuity_backlog_trend": trend,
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
