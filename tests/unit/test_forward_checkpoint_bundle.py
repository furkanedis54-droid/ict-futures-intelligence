from __future__ import annotations

from scripts.run_forward_checkpoint_bundle import MANIFESTS, summarize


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
        },
        "EXP-0028B": {
            "status": "COLLECTING_FORWARD_DEPENDENCE_PANEL",
            "complete_panel_hours": 17,
            "panel_coverage": 1.0,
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
    assert not any(report["authority"].values())


def test_summary_does_not_claim_joint_readiness_from_one_ready_gate() -> None:
    reports = _reports(operational_ready=True)
    reports["EXP-0033"]["status"] = "READY_FOR_FORWARD_STRATIFIED_ANALYSIS"

    report = summarize(reports, generated_at="2026-09-21T01:00:00+00:00")

    assert report["gates"]["EXP-0033"]["ready"] is True
    assert report["overall_status"] == "COLLECTING_FORWARD_EVIDENCE"
