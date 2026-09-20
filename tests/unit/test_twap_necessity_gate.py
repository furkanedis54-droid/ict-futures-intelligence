from copy import deepcopy
import sqlite3

from scripts.run_twap_necessity_gate import evaluate


MANIFEST = {
    "schema_version": 1,
    "experiment_id": "EXP-0030",
    "registered_at": "2026-09-20T20:50:00Z",
    "scheduling_policy_version": "large-order-scheduling-shadow-v1",
    "paper_policy_version": "exp0022-paper-market-ioc-v1",
    "reference_notionals_usdt": [1000, 10000, 50000],
    "readiness": {
        "minimum_genuine_confirmations": 30,
        "minimum_depth_capture_rate": 0.9,
        "minimum_decisions_per_notional": 30,
        "minimum_paper_terminal_coverage": 0.9,
        "maximum_orphan_scheduling_decisions": 0,
    },
    "tier_decision_thresholds": {
        "minimum_twap_candidate_rate": 0.2,
        "minimum_depth_veto_rate": 0.2,
        "minimum_direct_market_rate_to_reject_twap": 0.9,
    },
}


def database() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE htf_shadow_events (
            event_type TEXT, confirmed_signal_id TEXT, decision_time TEXT
        );
        CREATE TABLE htf_shadow_quote_assessments (
            confirmation_signal_id TEXT, evaluated_at TEXT
        );
        CREATE TABLE htf_depth_execution_snapshots (
            confirmation_signal_id TEXT, captured_at TEXT
        );
        CREATE TABLE execution_scheduling_decisions (
            confirmation_signal_id TEXT, decision_at TEXT, policy_version TEXT,
            reference_notional REAL, verdict TEXT
        );
        CREATE TABLE paper_order_events (
            order_id TEXT, sequence INTEGER, status TEXT, event_at TEXT,
            policy_version TEXT
        );
    """)
    return connection


def test_empty_sample_waits_without_dividing_by_zero() -> None:
    connection = database()
    try:
        report = evaluate(connection, deepcopy(MANIFEST))
        assert report["status"] == "COLLECTING_FORWARD_EXECUTION_EVIDENCE"
        assert report["depth_capture"]["rate"] is None
        assert all(tier["decision"] == "WAIT_EVIDENCE" for tier in report["tiers"])
        assert report["twap_implemented"] is False
    finally:
        connection.close()


def test_ready_sample_keeps_notional_decisions_separate() -> None:
    connection = database()
    timestamp = "2026-09-20T21:00:00+00:00"
    try:
        for index in range(30):
            confirmation_id = f"confirmation-{index}"
            connection.execute(
                "INSERT INTO htf_shadow_events VALUES (?,?,?)",
                ("CONFIRMED", confirmation_id, timestamp),
            )
            connection.execute(
                "INSERT INTO htf_shadow_quote_assessments VALUES (?,?)",
                (confirmation_id, timestamp),
            )
            connection.execute(
                "INSERT INTO htf_depth_execution_snapshots VALUES (?,?)",
                (confirmation_id, timestamp),
            )
            for notional, verdict in (
                (1000, "DIRECT_MARKET"),
                (10000, "TWAP_CANDIDATE"),
                (50000, "VETO_INSUFFICIENT_DEPTH"),
            ):
                connection.execute(
                    "INSERT INTO execution_scheduling_decisions VALUES (?,?,?,?,?)",
                    (
                        confirmation_id, timestamp,
                        "large-order-scheduling-shadow-v1", notional, verdict,
                    ),
                )
            connection.execute(
                "INSERT INTO paper_order_events VALUES (?,?,?,?,?)",
                (f"order-{index}", 1, "FILLED", timestamp, "exp0022-paper-market-ioc-v1"),
            )
        report = evaluate(connection, deepcopy(MANIFEST))

        assert report["status"] == "READY_FOR_TIER_DECISION"
        assert report["genuine_confirmations"] == 30
        assert report["depth_capture"]["rate"] == 1.0
        assert [tier["decision"] for tier in report["tiers"]] == [
            "REJECT_TWAP_KEEP_DIRECT_MARKET",
            "NOMINATE_PAPER_TWAP_ABLATION",
            "REJECT_TWAP_DEPTH_CAPACITY_INSUFFICIENT",
        ]
        assert all(report["checks"].values())
        assert report["active_decisions_changed"] is False
    finally:
        connection.close()


def test_recovered_confirmation_without_quote_is_not_execution_evidence() -> None:
    connection = database()
    try:
        connection.execute(
            "INSERT INTO htf_shadow_events VALUES (?,?,?)",
            ("CONFIRMED", "recovered-only", "2026-09-20T21:00:00+00:00"),
        )
        report = evaluate(connection, deepcopy(MANIFEST))
        assert report["genuine_confirmations"] == 0
        assert report["status"] == "COLLECTING_FORWARD_EXECUTION_EVIDENCE"
    finally:
        connection.close()
