from datetime import datetime, timedelta, timezone
import sqlite3

from adapters.database import SQLiteTradeJournal
from core.domain import (
    StrategyEvaluationObservation,
    StrategyEvaluationQuality,
    StrategyEvaluationStatus,
)
from scripts.run_strategy_pipeline_liveness import evaluate


START = datetime(2026, 9, 24, 1, tzinfo=timezone.utc)
MANIFEST = {
    "experiment_id": "EXP-0037",
    "registered_at": "2026-09-24T00:55:05Z",
    "cohort_id": "COHORT-100",
    "timeframe": "1h",
    "policy_version": "liveness-v1",
    "strategy_policy_version": "strategy-v1",
    "readiness": {
        "minimum_complete_live_hours": 1,
        "minimum_latest_symbol_coverage": 1.0,
        "maximum_latest_complete_age_hours": 2.0,
        "maximum_live_pipeline_errors": 0,
        "maximum_live_source_not_ready": 0,
    },
}


def observation(
    symbol: str,
    *,
    status: StrategyEvaluationStatus = StrategyEvaluationStatus.EVALUATED,
    quality: StrategyEvaluationQuality = StrategyEvaluationQuality.LIVE,
) -> StrategyEvaluationObservation:
    return StrategyEvaluationObservation(
        cohort_id="COHORT-100",
        symbol=symbol,
        timeframe="1h",
        event_time=START,
        available_at=START + timedelta(hours=1),
        observed_at=START + timedelta(hours=1, minutes=1),
        quality=quality,
        status=status,
        reason_code="TEST",
        active_candidate_count=0,
        new_entry_gap_count=1 if status is StrategyEvaluationStatus.EVALUATED else 0,
        generated_signal_count=0,
        error_type="RuntimeError" if status is StrategyEvaluationStatus.PIPELINE_ERROR else None,
        strategy_policy_version="strategy-v1",
        policy_version="liveness-v1",
    )


def test_observation_is_idempotent_and_preserves_live_quality() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        item = observation("BTCUSDT")
        first_id, first_inserted = journal.save_htf_strategy_evaluation(item)
        second_id, second_inserted = journal.save_htf_strategy_evaluation(item)
        rows = journal.all_htf_strategy_evaluations()
    finally:
        journal.close()

    assert first_id == second_id == item.observation_id
    assert first_inserted is True
    assert second_inserted is False
    assert len(rows) == 1
    assert rows[0]["quality"] == "LIVE"
    assert rows[0]["status"] == "EVALUATED"


def test_complete_healthy_hour_opens_only_liveness_readiness() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        journal.save_htf_strategy_evaluation(observation("BTCUSDT"))
        journal.save_htf_strategy_evaluation(observation(
            "ETHUSDT", status=StrategyEvaluationStatus.PREFILTER_NO_NEW_FVG
        ))
        report = evaluate(
            journal.connection,
            MANIFEST,
            expected_symbols={"BTCUSDT", "ETHUSDT"},
            now=START + timedelta(hours=2),
        )
    finally:
        journal.close()

    assert report["status"] == "READY_STRATEGY_PIPELINE_LIVENESS"
    assert report["complete_live_hours"] == 1
    assert report["latest_symbol_coverage"] == 1.0
    assert all(report["checks"].values())
    assert report["strategy_decisions_changed"] is False
    assert report["edge_claim_authorized"] is False
    assert report["promotion_authorized"] is False


def test_recovered_rows_and_pipeline_error_cannot_satisfy_live_gate() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        journal.save_htf_strategy_evaluation(observation(
            "BTCUSDT", quality=StrategyEvaluationQuality.RECOVERED
        ))
        journal.save_htf_strategy_evaluation(observation(
            "ETHUSDT", status=StrategyEvaluationStatus.PIPELINE_ERROR
        ))
        report = evaluate(
            journal.connection,
            MANIFEST,
            expected_symbols={"BTCUSDT", "ETHUSDT"},
            now=START + timedelta(hours=2),
        )
    finally:
        journal.close()

    assert report["status"] == "COLLECTING_STRATEGY_PIPELINE_LIVENESS"
    assert report["complete_live_hours"] == 0
    assert report["recovered_observations"] == 1
    assert report["live_status_counts"] == {"PIPELINE_ERROR": 1}
    assert report["checks"]["maximum_live_pipeline_errors"] is False


def test_missing_schema_fails_closed_without_crashing_checkpoint() -> None:
    connection = sqlite3.connect(":memory:")
    try:
        report = evaluate(
            connection,
            MANIFEST,
            expected_symbols={"BTCUSDT"},
            now=START + timedelta(hours=2),
        )
    finally:
        connection.close()

    assert report["schema_available"] is False
    assert report["checks"]["schema_available"] is False
    assert report["status"] == "COLLECTING_STRATEGY_PIPELINE_LIVENESS"
