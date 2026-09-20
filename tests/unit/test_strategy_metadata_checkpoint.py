from copy import deepcopy
import sqlite3

from scripts.run_strategy_metadata_checkpoint import evaluate


MANIFEST = {
    "experiment_id": "EXP-0033",
    "registered_at": "2026-09-20T21:39:00Z",
    "policy_version": "exp0033-forward-strategy-metadata-v1",
    "readiness": {
        "minimum_live_confirmations": 2,
        "minimum_live_metadata_capture_rate": 0.95,
        "maximum_identity_conflicts": 0,
        "require_complete_playbook_attribution": True,
    },
}


def database() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE htf_shadow_events (
            confirmed_signal_id TEXT, event_type TEXT, decision_time TEXT,
            collection_quality TEXT
        );
        CREATE TABLE htf_strategy_metadata (
            confirmation_signal_id TEXT, observed_at TEXT, quality TEXT,
            playbook_family TEXT, daily_value_location TEXT,
            fvg_body_band TEXT, confirmation_1h_band TEXT, policy_version TEXT
        );
    """)
    return connection


def test_empty_checkpoint_waits_without_promoting() -> None:
    connection = database()
    try:
        report = evaluate(connection, deepcopy(MANIFEST))
        assert report["status"] == "COLLECTING_FORWARD_STRATEGY_METADATA"
        assert report["live_metadata_capture_rate"] is None
        assert report["promotion_authorized"] is False
    finally:
        connection.close()


def test_recovered_rows_are_not_counted_as_live_capture() -> None:
    connection = database()
    timestamp = "2026-09-20T22:00:00+00:00"
    try:
        for index in range(2):
            confirmation = f"confirmation-{index}"
            connection.execute(
                "INSERT INTO htf_shadow_events VALUES (?,?,?,?)",
                (confirmation, "CONFIRMED", timestamp, "LIVE"),
            )
            connection.execute(
                "INSERT INTO htf_strategy_metadata VALUES (?,?,?,?,?,?,?,?)",
                (
                    confirmation, timestamp,
                    "LIVE" if index == 0 else "RECOVERED",
                    "HTF_LIQUIDITY_REVERSAL", "ALIGNED", "HIGH", "ELEVATED",
                    "exp0033-forward-strategy-metadata-v1",
                ),
            )
        report = evaluate(connection, deepcopy(MANIFEST))
        assert report["live_confirmations"] == 2
        assert report["live_metadata_captured"] == 1
        assert report["live_metadata_capture_rate"] == 0.5
        assert report["status"] == "COLLECTING_FORWARD_STRATEGY_METADATA"
    finally:
        connection.close()


def test_complete_live_capture_opens_analysis_but_not_promotion() -> None:
    connection = database()
    timestamp = "2026-09-20T22:00:00+00:00"
    try:
        for index in range(2):
            confirmation = f"confirmation-{index}"
            connection.execute(
                "INSERT INTO htf_shadow_events VALUES (?,?,?,?)",
                (confirmation, "CONFIRMED", timestamp, "LIVE"),
            )
            connection.execute(
                "INSERT INTO htf_strategy_metadata VALUES (?,?,?,?,?,?,?,?)",
                (
                    confirmation, timestamp, "LIVE", "TREND_CONTINUATION",
                    "MISALIGNED", "MODERATE", "TYPICAL",
                    "exp0033-forward-strategy-metadata-v1",
                ),
            )
        report = evaluate(connection, deepcopy(MANIFEST))
        assert report["status"] == "READY_FOR_FORWARD_STRATIFIED_ANALYSIS"
        assert all(report["checks"].values())
        assert report["promotion_authorized"] is False
    finally:
        connection.close()
