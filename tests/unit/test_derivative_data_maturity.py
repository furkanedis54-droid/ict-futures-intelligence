from __future__ import annotations

from datetime import datetime, timezone

import pytest

from data.derivative_data_maturity import evaluate_data_maturity


NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)
REQUIREMENTS = {
    "oi_panels": 8653,
    "funding_settlements": 91,
    "volume_bars": 2017,
    "live_hours": 24,
}


def checkpoint(*, healthy: bool = True) -> dict[str, object]:
    return {
        "health_ok": healthy,
        "inventory": {"matches_frozen_expectation": True},
        "authority": {
            "mode": "READ_ONLY_OBSERVATION_AUDIT",
            "annotation_authorized": False,
            "paper_orders": False,
            "real_order_submission": False,
            "strategy_decisions": False,
        },
        "operations": {
            "database_quick_check": "ok",
            "unresolved_gap_count": 0,
            "current_run_health": {"current_healthy": True},
            "backup": {
                "fresh": True,
                "verified": True,
                "hash_matches": True,
                "size_matches": True,
            },
        },
    }


def launch(
    *,
    oi: int = 8653,
    funding: int = 91,
    volume: int = 2017,
    live_hours: float = 24,
    extra_blocker: str | None = None,
) -> dict[str, object]:
    blockers = []
    values = {
        "OI_WARMUP_INCOMPLETE": (oi, 8653),
        "FUNDING_WARMUP_INCOMPLETE": (funding, 91),
        "VOLUME_WARMUP_INCOMPLETE": (volume, 2017),
        "LIVE_CONTINUITY_INCOMPLETE": (live_hours, 24),
    }
    for code, (observed, required) in values.items():
        if observed < required:
            blockers.append({"code": code})
    if extra_blocker:
        blockers.append({"code": extra_blocker})
    return {
        "readiness_attestation": {
            "minimum_contiguous_oi_panels": oi,
            "minimum_raw_funding_settlements": funding,
            "minimum_candidate_volume_bars": volume,
            "contiguous_live_hours": live_hours,
        },
        "blockers": blockers,
        "annotation_loader_invoked": False,
        "annotation_rows_read": False,
        "outcomes_read": False,
        "annotation_authorized": False,
        "runtime_changed": False,
        "order_authority": False,
    }


def regime(status: str = "BROAD") -> dict[str, object]:
    return {
        "status": status,
        "outcome_independent": True,
        "definitions_frozen": True,
        "outcomes_read": False,
        "summary": {"transition_count": 4},
    }


def test_natural_collection_is_independent_from_safe_authority() -> None:
    report = evaluate_data_maturity(
        checkpoint=checkpoint(),
        launch_report=launch(oi=1241, funding=18, volume=1239, live_hours=14),
        regime_summary=None,
        requirements=REQUIREMENTS,
        generated_at=NOW,
    )
    assert report["status"] == "COLLECTION_INCOMPLETE"
    assert report["lanes"]["data_integrity"]["safe"] is True
    assert report["lanes"]["research_authority"]["safe"] is True
    assert report["lanes"]["regime_representation"]["status"] == "NOT_EVALUATED"
    assert report["annotation_authorized"] is False


def test_integrity_block_has_precedence_over_natural_collection() -> None:
    report = evaluate_data_maturity(
        checkpoint=checkpoint(healthy=False),
        launch_report=launch(oi=1, funding=1, volume=1, live_hours=1),
        regime_summary=None,
        requirements=REQUIREMENTS,
        generated_at=NOW,
    )
    assert report["status"] == "DATA_INTEGRITY_BLOCKED"


def test_non_collection_launch_blocker_is_research_freeze_failure() -> None:
    report = evaluate_data_maturity(
        checkpoint=checkpoint(),
        launch_report=launch(extra_blocker="FROZEN_SOURCE_HASH_MISMATCH"),
        regime_summary=regime(),
        requirements=REQUIREMENTS,
        generated_at=NOW,
    )
    assert report["status"] == "RESEARCH_FREEZE_BLOCKED"
    assert report["lanes"]["research_authority"]["safe"] is False


def test_mature_collection_requires_regime_summary() -> None:
    report = evaluate_data_maturity(
        checkpoint=checkpoint(),
        launch_report=launch(),
        regime_summary=None,
        requirements=REQUIREMENTS,
        generated_at=NOW,
    )
    assert report["status"] == "REGIME_REPRESENTATION_UNAVAILABLE"


def test_launch_blockers_prevent_a_loosened_projection_config_from_passing() -> None:
    loosened = {
        "oi_panels": 1,
        "funding_settlements": 1,
        "volume_bars": 1,
        "live_hours": 1,
    }
    report = evaluate_data_maturity(
        checkpoint=checkpoint(),
        launch_report=launch(oi=1, funding=1, volume=1, live_hours=1),
        regime_summary=regime(),
        requirements=loosened,
        generated_at=NOW,
    )
    assert report["status"] == "COLLECTION_INCOMPLETE"
    assert report["lanes"]["collection_maturity"]["complete"] is False


def test_broad_or_narrow_frozen_regime_scope_can_reach_explicit_review() -> None:
    for status in ("BROAD", "NARROW"):
        report = evaluate_data_maturity(
            checkpoint=checkpoint(),
            launch_report=launch(),
            regime_summary=regime(status),
            requirements=REQUIREMENTS,
            generated_at=NOW,
        )
        assert report["status"] == "READY_FOR_EXPLICIT_BLIND_ANNOTATION_REVIEW"
        assert report["annotation_authorized"] is False
        assert report["outcomes_read"] is False


def test_regime_summary_fails_closed_on_outcome_or_definition_violation() -> None:
    invalid = regime()
    invalid["outcomes_read"] = True
    with pytest.raises(ValueError, match="outcomes"):
        evaluate_data_maturity(
            checkpoint=checkpoint(),
            launch_report=launch(),
            regime_summary=invalid,
            requirements=REQUIREMENTS,
            generated_at=NOW,
        )
