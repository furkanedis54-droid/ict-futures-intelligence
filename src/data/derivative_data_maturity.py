"""Pure, observation-only derivative data-maturity projection."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Mapping


class MaturityStatus(StrEnum):
    READY_FOR_EXPLICIT_BLIND_ANNOTATION_REVIEW = (
        "READY_FOR_EXPLICIT_BLIND_ANNOTATION_REVIEW"
    )
    COLLECTION_INCOMPLETE = "COLLECTION_INCOMPLETE"
    DATA_INTEGRITY_BLOCKED = "DATA_INTEGRITY_BLOCKED"
    RESEARCH_FREEZE_BLOCKED = "RESEARCH_FREEZE_BLOCKED"
    REGIME_REPRESENTATION_UNAVAILABLE = "REGIME_REPRESENTATION_UNAVAILABLE"


class RegimeRepresentation(StrEnum):
    NOT_EVALUATED = "NOT_EVALUATED"
    BROAD = "BROAD"
    NARROW = "NARROW"
    UNAVAILABLE = "UNAVAILABLE"


NATURAL_COLLECTION_BLOCKERS = frozenset({
    "OI_WARMUP_INCOMPLETE",
    "FUNDING_WARMUP_INCOMPLETE",
    "VOLUME_WARMUP_INCOMPLETE",
    "LIVE_CONTINUITY_INCOMPLETE",
})


def evaluate_data_maturity(
    *,
    checkpoint: Mapping[str, Any],
    launch_report: Mapping[str, Any],
    regime_summary: Mapping[str, Any] | None,
    requirements: Mapping[str, int | float],
    generated_at: datetime,
) -> dict[str, Any]:
    """Keep collection, integrity, regime scope, and authority independent."""
    generated_at = _utc(generated_at)
    attestation = launch_report.get("readiness_attestation", {})
    required = _requirements(requirements)
    requirement_results = {
        "oi_panels": _gate(
            attestation.get("minimum_contiguous_oi_panels"), required["oi_panels"]
        ),
        "funding_settlements": _gate(
            attestation.get("minimum_raw_funding_settlements"),
            required["funding_settlements"],
        ),
        "volume_bars": _gate(
            attestation.get("minimum_candidate_volume_bars"), required["volume_bars"]
        ),
        "live_hours": _gate(
            attestation.get("contiguous_live_hours"), required["live_hours"]
        ),
    }
    configured_requirements_satisfied = all(
        item["ready"] for item in requirement_results.values()
    )

    operations = checkpoint.get("operations", {})
    backup = operations.get("backup", {})
    current_run = operations.get("current_run_health", {})
    authority = checkpoint.get("authority", {})
    integrity_checks = {
        "checkpoint_health": checkpoint.get("health_ok") is True,
        "inventory_matches": checkpoint.get("inventory", {}).get(
            "matches_frozen_expectation"
        ) is True,
        "sqlite_quick_check": operations.get("database_quick_check") == "ok",
        "unresolved_gaps_zero": operations.get("unresolved_gap_count") == 0,
        "latest_collection_complete": current_run.get("current_healthy") is True,
        "backup_fresh_verified": all(
            backup.get(field) is True
            for field in ("fresh", "verified", "hash_matches", "size_matches")
        ),
        "checkpoint_observation_only": bool(
            authority.get("mode") == "READ_ONLY_OBSERVATION_AUDIT"
            and authority.get("annotation_authorized") is False
            and authority.get("paper_orders") is False
            and authority.get("real_order_submission") is False
            and authority.get("strategy_decisions") is False
        ),
    }
    integrity_ok = all(integrity_checks.values())

    blockers = tuple(launch_report.get("blockers", ()))
    blocker_codes = tuple(str(item.get("code", "UNKNOWN")) for item in blockers)
    natural_collection_blockers = tuple(
        code for code in blocker_codes if code in NATURAL_COLLECTION_BLOCKERS
    )
    non_collection_blockers = tuple(
        code for code in blocker_codes if code not in NATURAL_COLLECTION_BLOCKERS
    )
    collection_complete = bool(
        configured_requirements_satisfied and not natural_collection_blockers
    )
    authority_checks = {
        "annotation_loader_not_invoked": (
            launch_report.get("annotation_loader_invoked") is False
        ),
        "annotation_rows_not_read": launch_report.get("annotation_rows_read") is False,
        "outcomes_not_read": launch_report.get("outcomes_read") is False,
        "annotation_not_authorized": (
            launch_report.get("annotation_authorized") is False
        ),
        "runtime_unchanged": launch_report.get("runtime_changed") is False,
        "orders_disabled": launch_report.get("order_authority") is False,
        "no_non_collection_launch_blockers": not non_collection_blockers,
    }
    research_authority_safe = all(authority_checks.values())

    regime = _regime_lane(regime_summary, collection_complete=collection_complete)
    if not integrity_ok:
        status = MaturityStatus.DATA_INTEGRITY_BLOCKED
    elif not research_authority_safe:
        status = MaturityStatus.RESEARCH_FREEZE_BLOCKED
    elif not collection_complete:
        status = MaturityStatus.COLLECTION_INCOMPLETE
    elif regime["status"] in {
        RegimeRepresentation.NOT_EVALUATED,
        RegimeRepresentation.UNAVAILABLE,
    }:
        status = MaturityStatus.REGIME_REPRESENTATION_UNAVAILABLE
    else:
        status = MaturityStatus.READY_FOR_EXPLICIT_BLIND_ANNOTATION_REVIEW

    return {
        "schema_version": 1,
        "policy_id": "DERIVATIVE_DATA_MATURITY_REVIEW_V1",
        "generated_at": generated_at.isoformat(),
        "status": status.value,
        "lanes": {
            "collection_maturity": {
                "complete": collection_complete,
                "requirements": requirement_results,
                "launch_blocker_codes": list(natural_collection_blockers),
            },
            "data_integrity": {
                "safe": integrity_ok,
                "checks": integrity_checks,
            },
            "regime_representation": regime,
            "research_authority": {
                "safe": research_authority_safe,
                "checks": authority_checks,
                "launch_blocker_codes": list(blocker_codes),
                "non_collection_blocker_codes": list(non_collection_blockers),
            },
        },
        "annotation_authorized": False,
        "annotation_rows_read": False,
        "outcomes_read": False,
        "strategy_decisions_changed": False,
        "runtime_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def _gate(observed: Any, required: int | float) -> dict[str, Any]:
    valid = isinstance(observed, (int, float)) and not isinstance(observed, bool)
    return {
        "observed": observed,
        "required": required,
        "ready": bool(valid and observed >= required),
    }


def _requirements(values: Mapping[str, int | float]) -> dict[str, int | float]:
    expected = {
        "oi_panels", "funding_settlements", "volume_bars", "live_hours"
    }
    if set(values) != expected:
        raise ValueError("maturity requirements must contain the exact frozen keys")
    if any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or value <= 0
        for value in values.values()
    ):
        raise ValueError("maturity requirements must be positive numeric values")
    return dict(values)


def _regime_lane(
    summary: Mapping[str, Any] | None,
    *,
    collection_complete: bool,
) -> dict[str, Any]:
    if not collection_complete:
        return {
            "status": RegimeRepresentation.NOT_EVALUATED.value,
            "reason": "COLLECTION_MATURITY_INCOMPLETE",
            "outcome_independent": True,
            "definitions_frozen": False,
        }
    if summary is None:
        return {
            "status": RegimeRepresentation.UNAVAILABLE.value,
            "reason": "REGIME_SUMMARY_NOT_SUPPLIED",
            "outcome_independent": True,
            "definitions_frozen": False,
        }
    try:
        status = RegimeRepresentation(str(summary["status"]))
    except (KeyError, ValueError) as exc:
        raise ValueError("invalid regime representation status") from exc
    if status is RegimeRepresentation.NOT_EVALUATED:
        raise ValueError("mature collection cannot use NOT_EVALUATED regime status")
    if summary.get("outcome_independent") is not True:
        raise ValueError("regime summary must be outcome independent")
    if summary.get("definitions_frozen") is not True:
        raise ValueError("regime definitions must be frozen")
    if summary.get("outcomes_read") is not False:
        raise ValueError("regime summary must attest that outcomes were not read")
    return {
        "status": status.value,
        "reason": summary.get("reason"),
        "outcome_independent": True,
        "definitions_frozen": True,
        "outcomes_read": False,
        "summary": dict(summary.get("summary", {})),
    }


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    return value.astimezone(timezone.utc)
