from copy import deepcopy
import sqlite3

from scripts.run_forward_edge_readiness import evaluate


MANIFEST = {
    "schema_version": 1,
    "experiment_id": "EXP-0032",
    "registered_at": "2026-09-20T21:27:00Z",
    "reference_notionals_usdt": [1000, 10000, 50000],
    "cost_multipliers": [1, 2, 3],
    "readiness": {
        "minimum_closed_forward_trades": 50,
        "minimum_net_expectancy_r": 0.0,
        "minimum_profit_factor": 1.0,
        "maximum_drawdown_r": 10.0,
        "minimum_quote_capture_rate": 0.9,
        "minimum_complete_cost_stress_fraction": 0.9,
        "maximum_unrecovered_closed_bars": 0,
        "require_complete_playbook_attribution": True,
    },
}


def database(*, with_metadata: bool = False) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE htf_shadow_trade_plans (
            id TEXT, confirmation_signal_id TEXT, opened_at TEXT
        );
        CREATE TABLE htf_shadow_trade_observations (
            id TEXT, trade_id TEXT, observed_at TEXT, outcome TEXT, net_r REAL
        );
        CREATE TABLE htf_shadow_events (
            event_type TEXT, confirmed_signal_id TEXT, decision_time TEXT
        );
        CREATE TABLE htf_shadow_quote_assessments (
            confirmation_signal_id TEXT, evaluated_at TEXT
        );
        CREATE TABLE htf_cost_stress_results (
            trade_id TEXT, reference_notional REAL, multiplier INTEGER,
            status TEXT, net_r REAL
        );
        CREATE TABLE portfolio_risk_decisions (trade_id TEXT, verdict TEXT);
        CREATE TABLE execution_scheduling_decisions (
            trade_id TEXT, reference_notional REAL, verdict TEXT
        );
        CREATE TABLE collector_data_gaps (
            detected_at TEXT, expected_bars INTEGER, recovered_bars INTEGER
        );
    """)
    if with_metadata:
        connection.execute("""
            CREATE TABLE htf_strategy_metadata (
                confirmation_signal_id TEXT, playbook_family TEXT
            )
        """)
    return connection


def test_empty_sample_waits_and_never_claims_edge() -> None:
    connection = database()
    try:
        report = evaluate(connection, deepcopy(MANIFEST))
        assert report["status"] == "COLLECTING_FORWARD_EDGE_EVIDENCE"
        assert report["overall"]["count"] == 0
        assert report["edge_claim_authorized"] is False
        assert report["active_decisions_changed"] is False
        assert report["checks"]["no_unrecovered_closed_bars"] is True
    finally:
        connection.close()


def test_complete_positive_sample_passes_one_notional_without_pooling() -> None:
    connection = database(with_metadata=True)
    timestamp = "2026-09-20T22:00:00+00:00"
    try:
        for index in range(50):
            trade_id = f"trade-{index}"
            confirmation_id = f"confirmation-{index}"
            net_r = 1.0 if index % 2 == 0 else -0.25
            connection.execute(
                "INSERT INTO htf_shadow_trade_plans VALUES (?,?,?)",
                (trade_id, confirmation_id, timestamp),
            )
            connection.execute(
                "INSERT INTO htf_shadow_trade_observations VALUES (?,?,?,?,?)",
                (f"observation-{index}", trade_id, timestamp, "TARGET", net_r),
            )
            connection.execute(
                "INSERT INTO htf_shadow_events VALUES (?,?,?)",
                ("CONFIRMED", confirmation_id, timestamp),
            )
            connection.execute(
                "INSERT INTO htf_shadow_quote_assessments VALUES (?,?)",
                (confirmation_id, timestamp),
            )
            connection.execute(
                "INSERT INTO htf_strategy_metadata VALUES (?,?)",
                (confirmation_id, "HTF_LIQUIDITY_REVERSAL"),
            )
            connection.execute(
                "INSERT INTO portfolio_risk_decisions VALUES (?,?)",
                (trade_id, "APPROVE" if index % 3 else "VETO"),
            )
            connection.execute(
                "INSERT INTO execution_scheduling_decisions VALUES (?,?,?)",
                (trade_id, 1000, "DIRECT_MARKET"),
            )
            for multiplier, stressed_r in ((1, net_r), (2, net_r - 0.05), (3, net_r - 0.1)):
                connection.execute(
                    "INSERT INTO htf_cost_stress_results VALUES (?,?,?,?,?)",
                    (trade_id, 1000, multiplier, "COMPLETE", stressed_r),
                )

        report = evaluate(connection, deepcopy(MANIFEST))

        assert report["status"] == "READY_FOR_JOINT_EDGE_REVIEW"
        assert report["edge_evidence_gate_passed"] is True
        assert report["joint_review_required"] is True
        assert report["edge_claim_authorized"] is False
        assert [tier["decision"] for tier in report["cost_stress_by_notional"]] == [
            "PASS", "WAIT", "WAIT"
        ]
        assert report["playbook_attribution"] == {"attributed": 50, "closed": 50}
        assert all(report["checks"].values())
    finally:
        connection.close()


def test_winning_only_sample_has_unbounded_profit_factor_semantics() -> None:
    manifest = deepcopy(MANIFEST)
    manifest["readiness"]["minimum_closed_forward_trades"] = 1
    connection = database(with_metadata=True)
    timestamp = "2026-09-20T22:00:00+00:00"
    try:
        connection.execute(
            "INSERT INTO htf_shadow_trade_plans VALUES (?,?,?)",
            ("trade", "confirmation", timestamp),
        )
        connection.execute(
            "INSERT INTO htf_shadow_trade_observations VALUES (?,?,?,?,?)",
            ("observation", "trade", timestamp, "TARGET", 1.0),
        )
        connection.execute(
            "INSERT INTO htf_shadow_events VALUES (?,?,?)",
            ("CONFIRMED", "confirmation", timestamp),
        )
        connection.execute(
            "INSERT INTO htf_shadow_quote_assessments VALUES (?,?)",
            ("confirmation", timestamp),
        )
        connection.execute(
            "INSERT INTO htf_strategy_metadata VALUES (?,?)",
            ("confirmation", "HTF_LIQUIDITY_REVERSAL"),
        )
        for multiplier in (1, 2, 3):
            connection.execute(
                "INSERT INTO htf_cost_stress_results VALUES (?,?,?,?,?)",
                ("trade", 1000, multiplier, "COMPLETE", 1.0),
            )

        report = evaluate(connection, manifest)
        assert report["overall"]["profit_factor"] is None
        assert report["checks"]["profit_factor_above_one"] is True
        assert report["cost_stress_by_notional"][0]["decision"] == "PASS"
    finally:
        connection.close()
