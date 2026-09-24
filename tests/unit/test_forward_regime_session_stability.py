from copy import deepcopy
from datetime import datetime, timedelta, timezone
import sqlite3

from scripts.run_forward_regime_session_stability import (
    UNAVAILABLE,
    _dimension,
    _volatility_state,
    evaluate,
)


MANIFEST = {
    "experiment_id": "EXP-0036",
    "registered_at": "2026-09-24T00:31:14Z",
    "metadata_policy_version": "metadata-v1",
    "market_delivery_policy_version": "delivery-v1",
    "scheduling_policy_version": "scheduling-v1",
    "return_cohort_id": "COHORT-100",
    "return_timeframe": "1h",
    "return_policy_version": "returns-v1",
    "named_playbooks": ["TREND_CONTINUATION", "HTF_LIQUIDITY_REVERSAL"],
    "context_contract": {
        "utc_blocks": [
            {"label": "UTC_00_06", "start_hour": 0, "end_hour": 6},
            {"label": "UTC_06_12", "start_hour": 6, "end_hour": 12},
            {"label": "UTC_12_18", "start_hour": 12, "end_hour": 18},
            {"label": "UTC_18_24", "start_hour": 18, "end_hour": 24},
        ],
        "spread_threshold_bps": 2.0,
        "spread_labels": ["AT_OR_BELOW_2_BPS", "ABOVE_2_BPS"],
        "depth_reference_notionals_usdt": [1000.0, 10000.0, 50000.0],
        "depth_labels": [
            "DIRECT_MARKET", "TWAP_CANDIDATE", "VETO_INSUFFICIENT_DEPTH"
        ],
        "volatility_lookback_hours": 48,
        "volatility_recent_hours": 24,
        "volatility_labels": ["EXPANDING_24H", "NON_EXPANDING_24H"],
        "maximum_context_capture_lag_seconds": 30.0,
    },
    "readiness": {
        "minimum_closed_forward_trades": 8,
        "minimum_context_coverage": 0.95,
        "minimum_closed_per_named_playbook": 4,
        "minimum_closed_per_context_arm": 2,
        "minimum_symbols_per_context_arm": 2,
        "maximum_single_symbol_fraction": 0.5,
        "minimum_trades_per_chronological_half": 1,
    },
}


def database() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE htf_shadow_trade_plans (
            id TEXT, confirmation_signal_id TEXT, symbol TEXT, opened_at TEXT
        );
        CREATE TABLE htf_shadow_trade_observations (
            id TEXT, trade_id TEXT, observed_at TEXT, outcome TEXT, net_r REAL
        );
        CREATE TABLE htf_strategy_metadata (
            id TEXT, confirmation_signal_id TEXT, observed_at TEXT, quality TEXT,
            policy_version TEXT, playbook_family TEXT
        );
        CREATE TABLE htf_l1_execution_snapshots (
            id TEXT, confirmation_signal_id TEXT, captured_at TEXT,
            spread_bps REAL, policy_version TEXT
        );
        CREATE TABLE execution_scheduling_decisions (
            id TEXT, trade_id TEXT, reference_notional REAL, verdict TEXT,
            decision_at TEXT, policy_version TEXT
        );
        CREATE TABLE portfolio_return_observations (
            id TEXT, cohort_id TEXT, symbol TEXT, timeframe TEXT, event_time TEXT,
            available_at TEXT, observed_at TEXT, return_fraction REAL, quality TEXT,
            policy_version TEXT
        );
    """)
    return connection


def return_rows(*, observed_after_decision: bool = False) -> list[dict]:
    start = datetime(2026, 9, 21, tzinfo=timezone.utc)
    decision = start + timedelta(hours=49)
    rows = []
    for index in range(48):
        event_time = start + timedelta(hours=index)
        rows.append({
            "id": f"r-{index}",
            "event_time": event_time.isoformat(),
            "available_at": (event_time + timedelta(hours=1)).isoformat(),
            "observed_at": (
                decision + timedelta(hours=1)
                if observed_after_decision else event_time + timedelta(hours=1)
            ).isoformat(),
            "return_fraction": 0.001 if index < 24 else 0.002,
            "quality": "LIVE",
        })
    return rows


def test_volatility_state_is_prefix_causal_and_rejects_non_live_gaps() -> None:
    decision = datetime(2026, 9, 23, 1, tzinfo=timezone.utc)
    rows = return_rows()
    rows.append({
        "id": "future",
        "event_time": decision.isoformat(),
        "available_at": (decision + timedelta(hours=1)).isoformat(),
        "observed_at": (decision + timedelta(hours=1)).isoformat(),
        "return_fraction": 1.0,
        "quality": "LIVE",
    })

    assert _volatility_state(
        rows, decision_time=decision, lookback_hours=48, recent_hours=24
    ) == "EXPANDING_24H"

    rows[10]["quality"] = "RECOVERED"
    assert _volatility_state(
        rows, decision_time=decision, lookback_hours=48, recent_hours=24
    ) == UNAVAILABLE

    assert _volatility_state(
        return_rows(observed_after_decision=True),
        decision_time=decision,
        lookback_hours=48,
        recent_hours=24,
    ) == UNAVAILABLE


def test_small_context_arms_hide_outcomes() -> None:
    rules = deepcopy(MANIFEST["readiness"])
    rows = [{
        "trade_id": "t-1", "symbol": "BTCUSDT",
        "observed_at": "2026-09-24T02:00:00+00:00", "net_r": 4.0,
        "context": "A",
    }]

    report = _dimension(rows, field="context", labels=["A", "B"], rules=rules)

    assert report["status"] == "WAIT_SAMPLE"
    assert report["arms"]["A"]["count"] == 1
    assert report["arms"]["A"]["performance"] is None
    assert report["promotion_authorized"] is False


def test_empty_forward_sample_waits_and_keeps_all_authority_closed() -> None:
    connection = database()
    try:
        report = evaluate(connection, deepcopy(MANIFEST))
    finally:
        connection.close()

    assert report["status"] == "COLLECTING_FORWARD_CONTEXT_EVIDENCE"
    assert report["closed_forward_trades"] == 0
    assert report["context_attributed_closed_trades"] == 0
    assert report["coverage"]["metadata"] is None
    assert not any(report["checks"].values())
    assert report["strategy_decisions_changed"] is False
    assert report["regime_veto_authorized"] is False
    assert report["feature_nomination_authorized"] is False
    assert report["promotion_authorized"] is False


def test_post_decision_market_context_is_unavailable_not_future_filled() -> None:
    connection = database()
    opened = datetime(2026, 9, 24, 1, tzinfo=timezone.utc)
    connection.execute(
        "INSERT INTO htf_shadow_trade_plans VALUES (?,?,?,?)",
        ("trade-1", "confirmation-1", "BTCUSDT", opened.isoformat()),
    )
    connection.execute(
        "INSERT INTO htf_shadow_trade_observations VALUES (?,?,?,?,?)",
        (
            "outcome-1", "trade-1", (opened + timedelta(hours=2)).isoformat(),
            "TAKE_PROFIT", 1.0,
        ),
    )
    connection.execute(
        "INSERT INTO htf_strategy_metadata VALUES (?,?,?,?,?,?)",
        (
            "metadata-1", "confirmation-1", opened.isoformat(), "LIVE",
            "metadata-v1", "TREND_CONTINUATION",
        ),
    )
    connection.execute(
        "INSERT INTO htf_l1_execution_snapshots VALUES (?,?,?,?,?)",
        (
            "l1-1", "confirmation-1",
            (opened + timedelta(seconds=31)).isoformat(), 1.0, "delivery-v1",
        ),
    )
    for notional in (1000.0, 10000.0, 50000.0):
        connection.execute(
            "INSERT INTO execution_scheduling_decisions VALUES (?,?,?,?,?,?)",
            (
                f"schedule-{int(notional)}", "trade-1", notional,
                "DIRECT_MARKET", (opened + timedelta(seconds=31)).isoformat(),
                "scheduling-v1",
            ),
        )
    try:
        report = evaluate(connection, deepcopy(MANIFEST))
    finally:
        connection.close()

    assert report["context_attributed_closed_trades"] == 1
    assert report["coverage"]["utc_block"] == 1.0
    assert report["coverage"]["spread"] == 0.0
    assert report["coverage"]["depth_1000_usdt"] == 0.0
    assert report["coverage"]["depth_10000_usdt"] == 0.0
    assert report["coverage"]["depth_50000_usdt"] == 0.0
