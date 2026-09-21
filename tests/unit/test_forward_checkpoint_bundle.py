from __future__ import annotations

from datetime import datetime, timedelta, timezone

from scripts.run_forward_checkpoint_bundle import MANIFESTS, summarize
from scripts.run_portfolio_dependence_readiness import panel_freshness


def _freshness(status: str = "FRESH") -> dict:
    return {
        "monitor_only": True,
        "status": status,
        "latest_complete_age_hours": 0.25,
        "changes_readiness_decision": False,
    }


def _reports(*, operational_ready: bool = False) -> dict:
    return {
        "OPERATIONAL": {
            "funnel": {},
            "capture": {},
            "data_quality": {
                "issue_count": 0,
                "issues": {},
                "gap_summary": {
                    "total_recorded": 0,
                    "by_status": {},
                    "unresolved": 0,
                },
            },
            "checkpoints": {
                "operational_ready": operational_ready,
                "operational_confirmation_target": 30,
                "edge_closed_trade_target": 50,
            },
        },
        "EXP-0028": {
            "status": "COLLECTING_FORWARD_DEPENDENCE_PANEL",
            "complete_panel_hours": 18,
            "operational_freshness": _freshness(),
        },
        "EXP-0028B": {
            "status": "COLLECTING_FORWARD_DEPENDENCE_PANEL",
            "complete_panel_hours": 17,
            "panel_coverage": 1.0,
            "operational_freshness": _freshness(),
        },
        "EXP-0030": {
            "status": "COLLECTING_FORWARD_EXECUTION_EVIDENCE",
            "genuine_confirmations": 0,
        },
        "EXP-0032": {
            "status": "COLLECTING_FORWARD_EDGE_EVIDENCE",
            "overall": {"count": 0},
        },
        "EXP-0033": {
            "status": "COLLECTING_FORWARD_STRATEGY_METADATA",
            "live_metadata_capture_rate": None,
        },
        "EXP-0034": {
            "status": "COLLECTING_FORWARD_STRATIFIED_EVIDENCE",
            "ready_contrasts": 0,
        },
        "EXP-0035": {
            "status": "SELECTION_RISK_ACCOUNTING_READY_PBO_DEFERRED",
        },
    }


def test_summary_includes_both_dependence_cohorts_and_keeps_authority_closed() -> None:
    report = summarize(_reports(), generated_at="2026-09-21T01:00:00+00:00")

    assert tuple(report["gates"]) == tuple(MANIFESTS)
    assert report["evidence"]["core_60_panel_hours"] == 18
    assert report["evidence"]["cohort_100_panel_hours"] == 17
    assert report["gates"]["EXP-0035"]["ready"] is True
    assert report["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
    assert report["collector_health"]["fresh"] is True
    assert not any(report["authority"].values())


def test_summary_does_not_claim_joint_readiness_from_one_ready_gate() -> None:
    reports = _reports(operational_ready=True)
    reports["EXP-0033"]["status"] = "READY_FOR_FORWARD_STRATIFIED_ANALYSIS"

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["gates"]["EXP-0033"]["ready"] is True
    assert report["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"


def test_stale_panel_requests_attention_without_changing_authority() -> None:
    reports = _reports()
    reports["EXP-0028B"]["operational_freshness"] = _freshness("STALE")

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["overall_status"] == "OPERATIONAL_ATTENTION_REQUIRED"
    assert report["collector_health"]["fresh"] is False
    assert not any(report["authority"].values())


def test_panel_freshness_requires_complete_and_all_live_panels() -> None:
    available = datetime(2026, 9, 21, 1, tzinfo=timezone.utc)
    rows = [
        {
            "symbol": "BTCUSDT",
            "event_time": "2026-09-21T00:00:00+00:00",
            "available_at": available.isoformat(),
            "quality": "LIVE",
        },
        {
            "symbol": "ETHUSDT",
            "event_time": "2026-09-21T00:00:00+00:00",
            "available_at": available.isoformat(),
            "quality": "LIVE",
        },
        {
            "symbol": "BTCUSDT",
            "event_time": "2026-09-21T01:00:00+00:00",
            "available_at": (available + timedelta(hours=1)).isoformat(),
            "quality": "LIVE",
        },
    ]

    report = panel_freshness(
        rows,
        ["BTCUSDT", "ETHUSDT"],
        now=available + timedelta(hours=1, minutes=30),
    )

    assert report["status"] == "FRESH"
    assert report["latest_complete_event_time"] == "2026-09-21T00:00:00+00:00"
    assert report["latest_live_complete_event_time"] == "2026-09-21T00:00:00+00:00"
    assert report["latest_complete_age_hours"] == 1.5
    assert report["latest_observed_missing_symbols"] == ["ETHUSDT"]
    assert report["changes_readiness_decision"] is False
