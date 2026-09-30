"""Fail-closed read-only projection of derivative maturity and regime scope."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any


MATURITY_POLICY = "configs/operations/derivative_data_maturity_review_v1.json"
REGIME_POLICY = "configs/operations/derivative_regime_summary_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _age_seconds(value: Any, *, now: datetime) -> float:
    observed_at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if observed_at.tzinfo is None or observed_at.utcoffset() is None:
        raise ValueError("status timestamp must be timezone-aware")
    return max(
        0.0,
        (now.astimezone(timezone.utc) - observed_at.astimezone(timezone.utc))
        .total_seconds(),
    )


def _safe_maturity(report: dict[str, Any]) -> None:
    if report.get("schema_version") != 1:
        raise ValueError("maturity report schema mismatch")
    for field in (
        "annotation_authorized",
        "annotation_rows_read",
        "outcomes_read",
        "strategy_decisions_changed",
        "runtime_changed",
        "paper_orders",
        "real_orders",
    ):
        if report.get(field) is not False:
            raise ValueError(f"unsafe maturity report field: {field}")
    lanes = report.get("lanes")
    if not isinstance(lanes, dict) or set(lanes) != {
        "collection_maturity",
        "data_integrity",
        "regime_representation",
        "research_authority",
    }:
        raise ValueError("maturity report lanes are missing or unexpected")


def _safe_regime(report: dict[str, Any]) -> None:
    if report.get("schema_version") != 1:
        raise ValueError("regime report schema mismatch")
    if report.get("outcome_independent") is not True:
        raise ValueError("regime report is not outcome independent")
    if report.get("definitions_frozen") is not True:
        raise ValueError("regime definitions are not frozen")
    for field in ("outcomes_read", "strategy_candidates_read"):
        if report.get(field) is not False:
            raise ValueError(f"unsafe regime report field: {field}")
    if report.get("status") not in {"UNAVAILABLE", "BROAD", "NARROW"}:
        raise ValueError("unexpected regime report status")


def _safe_refresh(report: dict[str, Any]) -> None:
    if (
        report.get("schema_version") != 1
        or report.get("authority") != "READ_ONLY_RESEARCH_OBSERVABILITY"
    ):
        raise ValueError("refresh heartbeat contract mismatch")
    for field in (
        "annotation_authorized",
        "outcomes_read",
        "strategy_decisions_changed",
        "runtime_changed",
        "paper_orders",
        "real_orders",
    ):
        if report.get(field) is not False:
            raise ValueError(f"unsafe refresh heartbeat field: {field}")


def read_derivative_data_maturity_status(
    root: Path, *, now: datetime
) -> dict[str, Any]:
    """Read persisted evidence only; never refresh data or authorize research."""
    try:
        maturity_policy = _json(root / MATURITY_POLICY)
        regime_policy = _json(root / REGIME_POLICY)
        if maturity_policy.get("authority") != "READ_ONLY_OUTCOME_BLIND_PROJECTION":
            raise ValueError("unsafe maturity policy authority")
        if (
            regime_policy.get("authority")
            != "OUTCOME_INDEPENDENT_SCOPE_DESCRIPTION_ONLY"
        ):
            raise ValueError("unsafe regime policy authority")

        maturity = _json(root / str(maturity_policy["output_path"]))
        _safe_maturity(maturity)
        maturity_age = _age_seconds(maturity["generated_at"], now=now)
        maturity_max_age = int(maturity_policy["maximum_status_age_seconds"])

        regime = _json(root / str(regime_policy["output_path"]))
        _safe_regime(regime)
        regime_age = _age_seconds(regime["cutoff_at"], now=now)
        regime_max_age = int(regime_policy["maximum_status_age_seconds"])

        refresh = _json(root / str(maturity_policy["refresh_heartbeat_path"]))
        _safe_refresh(refresh)
        refresh_age = _age_seconds(refresh["generated_at"], now=now)
        refresh_fresh = refresh_age <= maturity_max_age
        refresh_ok = refresh.get("status") == "COMPLETE" and refresh_fresh

        collection_complete = (
            maturity["lanes"]["collection_maturity"].get("complete") is True
        )
        maturity_fresh = maturity_age <= maturity_max_age
        regime_fresh = regime_age <= regime_max_age
        integrity_safe = maturity["lanes"]["data_integrity"].get("safe") is True
        authority_safe = (
            maturity["lanes"]["research_authority"].get("safe") is True
        )
        attention_required = bool(
            not maturity_fresh
            or not refresh_ok
            or not integrity_safe
            or not authority_safe
            or (collection_complete and not regime_fresh)
        )
        return {
            "status": maturity["status"],
            "fresh": bool(
                maturity_fresh
                and refresh_ok
                and (regime_fresh or not collection_complete)
            ),
            "attention_required": attention_required,
            "generated_at": maturity["generated_at"],
            "age_seconds": maturity_age,
            "maximum_age_seconds": maturity_max_age,
            "lanes": maturity["lanes"],
            "refresh": {
                "status": refresh.get("status"),
                "generated_at": refresh["generated_at"],
                "age_seconds": refresh_age,
                "maximum_age_seconds": maturity_max_age,
                "fresh": refresh_fresh,
                "steps": refresh.get("steps", {}),
                "error": refresh.get("error"),
            },
            "regime_scope_preview": {
                "status": regime["status"],
                "reason": regime.get("reason"),
                "cutoff_at": regime["cutoff_at"],
                "age_seconds": regime_age,
                "maximum_age_seconds": regime_max_age,
                "fresh": regime_fresh,
                "summary": regime.get("summary", {}),
                "outcome_independent": True,
            },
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
            "attention_required": True,
            "error": f"{type(exc).__name__}: {str(exc)[:240]}",
            "annotation_authorized": False,
            "order_authority": False,
            "changes_trading_decisions": False,
        }
