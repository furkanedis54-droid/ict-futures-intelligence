"""Thread-safe SQLite trade journal with delivery and entry lifecycle facts."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any

from core.domain import (
    ExitPlan,
    BookWalkEstimate,
    DepthExecutionSnapshot,
    CostStressResult,
    CollectionDataGap,
    PaperOrderEvent,
    PortfolioRiskDecision,
    PortfolioExposure,
    PortfolioReturnObservation,
    StrategyMetadataObservation,
    StrategyEvaluationObservation,
    ExecutionSchedulingDecision,
    L1ExecutionSnapshot,
    HTFShadowTradeObservation,
    HTFShadowTradePlan,
    MarketDeliveryAssessment,
    OpportunityAssessment,
    TradeSignal,
    trade_signal_id,
)


class SQLiteTradeJournal:
    BUSY_TIMEOUT_MILLISECONDS = 30_000

    def __init__(self, path: str | Path = "data/trade_journal.sqlite3") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(
            self.path,
            check_same_thread=False,
            timeout=self.BUSY_TIMEOUT_MILLISECONDS / 1000,
        )
        self.connection.row_factory = sqlite3.Row
        # Long restart reconciliation can overlap short read-only health checks.
        # Wait out those transient locks; a persistent lock still raises and is
        # handled by the external supervisor instead of dropping facts.
        self.connection.execute(
            f"PRAGMA busy_timeout = {self.BUSY_TIMEOUT_MILLISECONDS}"
        )
        self.connection.execute("PRAGMA foreign_keys = ON")
        self._lock = RLock()
        self._initialize()

    def _initialize(self) -> None:
        with self._lock:
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS signals (
                    id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL DEFAULT '15m',
                    direction TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    tp1 REAL NOT NULL,
                    tp2 REAL NOT NULL,
                    rr_ratio REAL NOT NULL,
                    timestamp TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('PENDING','WIN','LOSS','EXPIRED')),
                    entry_triggered_at TEXT,
                    observed_bars INTEGER NOT NULL DEFAULT 0,
                    notification_status TEXT NOT NULL DEFAULT 'PENDING',
                    notification_error TEXT,
                    notified_at TEXT
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS shadow_exit_plans (
                    id TEXT PRIMARY KEY,
                    signal_id TEXT NOT NULL,
                    policy TEXT NOT NULL,
                    policy_version TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    targets_json TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow IN (0,1)),
                    FOREIGN KEY(signal_id) REFERENCES signals(id)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS shadow_delivery_assessments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_id TEXT NOT NULL,
                    setup_type TEXT NOT NULL,
                    entry_policy TEXT NOT NULL,
                    policy_version TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    reason_code TEXT NOT NULL,
                    signal_created_at TEXT NOT NULL,
                    dispatch_started_at TEXT NOT NULL,
                    evaluated_at TEXT NOT NULL,
                    current_price REAL NOT NULL,
                    entry_distance_r REAL NOT NULL,
                    detection_latency_ms REAL NOT NULL,
                    quote_latency_ms REAL NOT NULL,
                    valid_until TEXT NOT NULL,
                    entry_touched_at TEXT,
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    FOREIGN KEY(signal_id) REFERENCES signals(id)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_shadow_events (
                    id TEXT PRIMARY KEY,
                    base_signal_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    reason_code TEXT,
                    decision_time TEXT NOT NULL,
                    policy_version TEXT NOT NULL,
                    side TEXT NOT NULL,
                    base_created_at TEXT NOT NULL,
                    base_entry REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    take_profit REAL NOT NULL,
                    base_rr REAL NOT NULL,
                    confirmed_signal_id TEXT,
                    confirmed_entry REAL,
                    confirmed_rr REAL,
                    collection_quality TEXT NOT NULL DEFAULT 'UNKNOWN'
                        CHECK(collection_quality IN ('LIVE','RECOVERED','UNKNOWN')),
                    shadow INTEGER NOT NULL CHECK(shadow=1)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_shadow_quote_assessments (
                    id TEXT PRIMARY KEY,
                    base_signal_id TEXT NOT NULL,
                    confirmation_signal_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    reason_code TEXT NOT NULL,
                    confirmation_at TEXT NOT NULL,
                    evaluated_at TEXT NOT NULL,
                    modeled_entry REAL NOT NULL,
                    current_price REAL NOT NULL,
                    adverse_entry_drift_r REAL NOT NULL,
                    live_rr REAL NOT NULL,
                    confirmation_age_ms REAL NOT NULL,
                    quote_latency_ms REAL NOT NULL,
                    policy_version TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_shadow_trade_plans (
                    id TEXT PRIMARY KEY,
                    base_signal_id TEXT NOT NULL,
                    confirmation_signal_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    take_profit REAL NOT NULL,
                    opened_at TEXT NOT NULL,
                    commission_rate REAL NOT NULL,
                    policy_version TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_l1_execution_snapshots (
                    id TEXT PRIMARY KEY,
                    confirmation_signal_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    captured_at TEXT NOT NULL,
                    book_event_at TEXT NOT NULL,
                    mark_event_at TEXT NOT NULL,
                    bid_price REAL NOT NULL,
                    bid_quantity REAL NOT NULL,
                    ask_price REAL NOT NULL,
                    ask_quantity REAL NOT NULL,
                    mid_price REAL NOT NULL,
                    spread REAL NOT NULL,
                    spread_bps REAL NOT NULL,
                    mark_price REAL NOT NULL,
                    index_price REAL NOT NULL,
                    funding_rate REAL NOT NULL,
                    next_funding_at TEXT NOT NULL,
                    policy_version TEXT NOT NULL,
                    schema_version INTEGER NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_shadow_trade_observations (
                    id TEXT PRIMARY KEY,
                    trade_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    mfe_r REAL NOT NULL,
                    mae_r REAL NOT NULL,
                    gross_r REAL,
                    fees_r REAL,
                    net_r REAL,
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    FOREIGN KEY(trade_id) REFERENCES htf_shadow_trade_plans(id)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_depth_execution_snapshots (
                    id TEXT PRIMARY KEY,
                    confirmation_signal_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    captured_at TEXT NOT NULL,
                    event_at TEXT NOT NULL,
                    transaction_at TEXT NOT NULL,
                    last_update_id INTEGER NOT NULL,
                    bids_json TEXT NOT NULL,
                    asks_json TEXT NOT NULL,
                    requested_limit INTEGER NOT NULL,
                    policy_version TEXT NOT NULL,
                    schema_version INTEGER NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_depth_book_walk_estimates (
                    id TEXT PRIMARY KEY,
                    snapshot_id TEXT NOT NULL,
                    side TEXT NOT NULL,
                    requested_quote_notional REAL NOT NULL,
                    target_base_quantity REAL NOT NULL,
                    filled_base_quantity REAL NOT NULL,
                    fill_fraction REAL NOT NULL,
                    average_price REAL NOT NULL,
                    worst_price REAL NOT NULL,
                    top_price REAL NOT NULL,
                    slippage_bps REAL NOT NULL,
                    size_to_top_ratio REAL NOT NULL,
                    consumed_levels INTEGER NOT NULL,
                    visible_quote_notional REAL NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    FOREIGN KEY(snapshot_id) REFERENCES htf_depth_execution_snapshots(id)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_cost_stress_results (
                    id TEXT PRIMARY KEY,
                    trade_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    reference_notional REAL NOT NULL,
                    multiplier INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    visible_fill_fraction REAL NOT NULL,
                    funding_events INTEGER NOT NULL,
                    gross_r REAL NOT NULL,
                    commission_r REAL NOT NULL,
                    spread_r REAL NOT NULL,
                    slippage_r REAL,
                    funding_r REAL NOT NULL,
                    net_r REAL,
                    policy_version TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    FOREIGN KEY(trade_id) REFERENCES htf_shadow_trade_plans(id)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS paper_order_events (
                    id TEXT PRIMARY KEY,
                    order_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    trade_id TEXT NOT NULL,
                    confirmation_signal_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    requested_quote_notional REAL NOT NULL,
                    requested_base_quantity REAL NOT NULL,
                    cumulative_filled_base_quantity REAL NOT NULL,
                    average_fill_price REAL,
                    status TEXT NOT NULL,
                    reason_code TEXT NOT NULL,
                    event_at TEXT NOT NULL,
                    depth_update_id INTEGER,
                    policy_version TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    UNIQUE(order_id, sequence),
                    FOREIGN KEY(trade_id) REFERENCES htf_shadow_trade_plans(id)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS portfolio_risk_decisions (
                    id TEXT PRIMARY KEY,
                    trade_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    cluster_name TEXT NOT NULL,
                    decision_at TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    reason_code TEXT NOT NULL,
                    proposed_risk_r REAL NOT NULL,
                    total_risk_before_r REAL NOT NULL,
                    directional_risk_before_r REAL NOT NULL,
                    cluster_risk_before_r REAL NOT NULL,
                    symbol_risk_before_r REAL NOT NULL,
                    max_total_risk_r REAL NOT NULL,
                    max_directional_risk_r REAL NOT NULL,
                    max_cluster_risk_r REAL NOT NULL,
                    max_symbol_risk_r REAL NOT NULL,
                    policy_version TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    FOREIGN KEY(trade_id) REFERENCES htf_shadow_trade_plans(id)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS execution_scheduling_decisions (
                    id TEXT PRIMARY KEY,
                    trade_id TEXT NOT NULL,
                    confirmation_signal_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL,
                    reference_notional REAL NOT NULL,
                    decision_at TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    reason_code TEXT NOT NULL,
                    visible_fill_fraction REAL NOT NULL,
                    size_to_top_ratio REAL NOT NULL,
                    consumed_levels INTEGER NOT NULL,
                    estimated_slippage_bps REAL NOT NULL,
                    max_direct_top_ratio REAL NOT NULL,
                    max_direct_levels INTEGER NOT NULL,
                    max_direct_slippage_bps REAL NOT NULL,
                    policy_version TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    FOREIGN KEY(trade_id) REFERENCES htf_shadow_trade_plans(id)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS collector_data_gaps (
                    id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    missing_from TEXT NOT NULL,
                    missing_to TEXT NOT NULL,
                    detected_at TEXT NOT NULL,
                    expected_bars INTEGER NOT NULL,
                    recovered_bars INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    policy_version TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS portfolio_return_observations (
                    id TEXT PRIMARY KEY,
                    cohort_id TEXT NOT NULL,
                    venue TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    event_time TEXT NOT NULL,
                    available_at TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    previous_close REAL NOT NULL,
                    close REAL NOT NULL,
                    return_fraction REAL NOT NULL,
                    quality TEXT NOT NULL CHECK(quality IN ('LIVE','RECOVERED')),
                    policy_version TEXT NOT NULL,
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    UNIQUE(cohort_id, symbol, timeframe, event_time)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_strategy_metadata (
                    id TEXT PRIMARY KEY,
                    cohort_id TEXT NOT NULL,
                    base_signal_id TEXT NOT NULL,
                    confirmation_signal_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    quality TEXT NOT NULL CHECK(quality IN ('LIVE','RECOVERED')),
                    playbook_family TEXT NOT NULL,
                    playbook_reason TEXT NOT NULL,
                    daily_direction_at_sweep TEXT,
                    daily_break_type_at_sweep TEXT,
                    daily_value_location TEXT NOT NULL,
                    daily_range_position REAL,
                    fvg_middle_body_fraction REAL,
                    fvg_body_band TEXT NOT NULL,
                    confirmation_1h_relative_volume REAL,
                    confirmation_1h_band TEXT NOT NULL,
                    playbook_policy_version TEXT NOT NULL,
                    pd_array_policy_version TEXT NOT NULL,
                    participation_policy_version TEXT NOT NULL,
                    policy_version TEXT NOT NULL,
                    schema_version INTEGER NOT NULL CHECK(schema_version=1),
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    UNIQUE(confirmation_signal_id, policy_version)
                )"""
            )
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS htf_strategy_evaluations (
                    id TEXT PRIMARY KEY,
                    cohort_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    event_time TEXT NOT NULL,
                    available_at TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    quality TEXT NOT NULL CHECK(quality IN ('LIVE','RECOVERED')),
                    status TEXT NOT NULL CHECK(status IN (
                        'EVALUATED','PREFILTER_NO_NEW_FVG',
                        'SOURCE_NOT_READY','PIPELINE_ERROR'
                    )),
                    reason_code TEXT NOT NULL,
                    active_candidate_count INTEGER NOT NULL,
                    new_entry_gap_count INTEGER NOT NULL,
                    generated_signal_count INTEGER NOT NULL,
                    error_type TEXT,
                    strategy_policy_version TEXT NOT NULL,
                    policy_version TEXT NOT NULL,
                    schema_version INTEGER NOT NULL CHECK(schema_version=1),
                    shadow INTEGER NOT NULL CHECK(shadow=1),
                    UNIQUE(cohort_id, symbol, timeframe, event_time, policy_version)
                )"""
            )
            existing = {
                row["name"]
                for row in self.connection.execute("PRAGMA table_info(signals)")
            }
            migrations = {
                "entry_triggered_at": "TEXT",
                "timeframe": "TEXT NOT NULL DEFAULT '15m'",
                "observed_bars": "INTEGER NOT NULL DEFAULT 0",
                "notification_status": "TEXT NOT NULL DEFAULT 'UNKNOWN'",
                "notification_error": "TEXT",
                "notified_at": "TEXT",
            }
            for name, definition in migrations.items():
                if name not in existing:
                    self.connection.execute(
                        f"ALTER TABLE signals ADD COLUMN {name} {definition}"
                    )
            htf_event_columns = {
                row["name"]
                for row in self.connection.execute(
                    "PRAGMA table_info(htf_shadow_events)"
                )
            }
            if "collection_quality" not in htf_event_columns:
                self.connection.execute(
                    """ALTER TABLE htf_shadow_events ADD COLUMN
                       collection_quality TEXT NOT NULL DEFAULT 'UNKNOWN'
                       CHECK(collection_quality IN ('LIVE','RECOVERED','UNKNOWN'))"""
                )
            self.connection.commit()

    def save_htf_strategy_evaluation(
        self, observation: StrategyEvaluationObservation
    ) -> tuple[str, bool]:
        """Persist one immutable strategy-pipeline liveness fact."""
        if not isinstance(observation, StrategyEvaluationObservation):
            raise TypeError("observation must be a StrategyEvaluationObservation")
        payload = (
            observation.observation_id,
            observation.cohort_id,
            observation.symbol,
            observation.timeframe,
            observation.event_time.isoformat(),
            observation.available_at.isoformat(),
            observation.observed_at.isoformat(),
            observation.quality.value,
            observation.status.value,
            observation.reason_code,
            observation.active_candidate_count,
            observation.new_entry_gap_count,
            observation.generated_signal_count,
            observation.error_type,
            observation.strategy_policy_version,
            observation.policy_version,
            observation.schema_version,
            1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO htf_strategy_evaluations (
                    id, cohort_id, symbol, timeframe, event_time, available_at,
                    observed_at, quality, status, reason_code,
                    active_candidate_count, new_entry_gap_count,
                    generated_signal_count, error_type, strategy_policy_version,
                    policy_version,
                    schema_version, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    "SELECT * FROM htf_strategy_evaluations WHERE id=?",
                    (observation.observation_id,),
                ).fetchone()
                stable_indexes = tuple(index for index in range(18) if index != 6)
                if tuple(existing[index] for index in stable_indexes) != tuple(
                    payload[index] for index in stable_indexes
                ):
                    raise ValueError("immutable strategy evaluation conflicts")
            self.connection.commit()
        return observation.observation_id, cursor.rowcount == 1

    def all_htf_strategy_evaluations(
        self, limit: int = 20000
    ) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 200000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM htf_strategy_evaluations
                   ORDER BY event_time, symbol LIMIT ?""", (limit,)
            ))

    def save_htf_strategy_metadata(
        self, observation: StrategyMetadataObservation
    ) -> tuple[str, bool]:
        """Persist one immutable observation without strategy authority."""
        if not isinstance(observation, StrategyMetadataObservation):
            raise TypeError("observation must be a StrategyMetadataObservation")
        playbook = observation.playbook
        pd_array = observation.pd_array
        participation = observation.participation
        observation_id = (
            f"{observation.confirmation_signal_id}:{observation.policy_version}"
        )
        payload = (
            observation_id,
            observation.cohort_id,
            observation.base_signal_id,
            observation.confirmation_signal_id,
            observation.symbol,
            observation.observed_at.isoformat(),
            observation.quality.value,
            playbook.family.value,
            playbook.reason.value,
            (
                playbook.daily_direction_at_sweep.value
                if playbook.daily_direction_at_sweep is not None else None
            ),
            (
                playbook.daily_break_type_at_sweep.value
                if playbook.daily_break_type_at_sweep is not None else None
            ),
            pd_array.daily_value_location.value,
            pd_array.daily_range_position,
            pd_array.fvg_middle_body_fraction,
            pd_array.fvg_body_band.value,
            participation.confirmation_1h_relative_volume,
            participation.confirmation_1h_band.value,
            playbook.policy_version,
            pd_array.policy_version,
            participation.policy_version,
            observation.policy_version,
            observation.schema_version,
            1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO htf_strategy_metadata (
                    id, cohort_id, base_signal_id, confirmation_signal_id, symbol,
                    observed_at, quality, playbook_family, playbook_reason,
                    daily_direction_at_sweep, daily_break_type_at_sweep,
                    daily_value_location, daily_range_position,
                    fvg_middle_body_fraction, fvg_body_band,
                    confirmation_1h_relative_volume, confirmation_1h_band,
                    playbook_policy_version, pd_array_policy_version,
                    participation_policy_version, policy_version,
                    schema_version, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    "SELECT * FROM htf_strategy_metadata WHERE id=?",
                    (observation_id,),
                ).fetchone()
                if tuple(existing) != payload:
                    raise ValueError("immutable strategy metadata conflicts")
            self.connection.commit()
        return observation_id, cursor.rowcount == 1

    def all_htf_strategy_metadata(self, limit: int = 5000) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 20000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM htf_strategy_metadata
                   ORDER BY observed_at DESC, id DESC LIMIT ?""", (limit,)
            ))

    def save_signal(self, signal: Any) -> str:
        signal_id, _inserted = self.save_signal_if_new(signal)
        return signal_id

    def save_signal_if_new(self, signal: Any) -> tuple[str, bool]:
        """Atomically persist a setup and report whether this call claimed it."""
        signal_id = (
            f"{signal.symbol}:{signal.timeframe}:"
            f"{signal.created_at.isoformat()}:{signal.side.value}"
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO signals (
                    id, symbol, timeframe, direction, entry_price, stop_loss, tp1, tp2,
                    rr_ratio, timestamp, status, notification_status
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    signal_id,
                    signal.symbol,
                    signal.timeframe,
                    signal.side.value,
                    signal.entry_price,
                    signal.stop_loss,
                    signal.take_profit_1,
                    signal.take_profit_2,
                    signal.risk_reward_ratio,
                    signal.created_at.isoformat(),
                    "PENDING",
                    "PENDING",
                ),
            )
            self.connection.commit()
        return signal_id, cursor.rowcount == 1

    def pending_signals(self) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self.connection.execute(
                    "SELECT * FROM signals WHERE status='PENDING' ORDER BY timestamp"
                )
            )

    def all_signals(self, limit: int = 500) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            return list(
                self.connection.execute(
                    "SELECT * FROM signals ORDER BY timestamp DESC LIMIT ?", (limit,)
                )
            )

    def update_status(self, signal_id: str, status: str) -> None:
        if status not in {"PENDING", "WIN", "LOSS", "EXPIRED"}:
            raise ValueError("invalid signal status")
        with self._lock:
            self.connection.execute(
                "UPDATE signals SET status=? WHERE id=?", (status, signal_id)
            )
            self.connection.commit()

    def record_observation(self, signal_id: str) -> int:
        with self._lock:
            self.connection.execute(
                "UPDATE signals SET observed_bars=observed_bars+1 WHERE id=?",
                (signal_id,),
            )
            self.connection.commit()
            row = self.connection.execute(
                "SELECT observed_bars FROM signals WHERE id=?", (signal_id,)
            ).fetchone()
            return int(row[0]) if row else 0

    def mark_entry_triggered(self, signal_id: str, timestamp: datetime) -> None:
        with self._lock:
            self.connection.execute(
                """UPDATE signals
                   SET entry_triggered_at=COALESCE(entry_triggered_at, ?)
                   WHERE id=?""",
                (timestamp.isoformat(), signal_id),
            )
            self.connection.commit()

    def mark_notification(
        self,
        signal_id: str,
        *,
        sent: bool | None = None,
        status: str | None = None,
        error: str | None = None,
        notified_at: datetime | None = None,
    ) -> None:
        resolved_status = status or ("SENT" if sent else "FAILED")
        if resolved_status not in {"SENT", "FAILED", "UNCERTAIN"}:
            raise ValueError("invalid notification status")
        with self._lock:
            self.connection.execute(
                """UPDATE signals SET notification_status=?, notification_error=?,
                   notified_at=? WHERE id=?""",
                (
                    resolved_status,
                    None if resolved_status == "SENT" else (error or "Unknown delivery failure")[:500],
                    notified_at.isoformat() if resolved_status == "SENT" and notified_at else None,
                    signal_id,
                ),
            )
            self.connection.commit()

    def save_shadow_exit_plan(
        self, signal_id: str, plan: ExitPlan
    ) -> tuple[str, bool]:
        """Persist an immutable research plan without changing signal decisions.

        Repeating the exact same fact is idempotent. Reusing an identity for a
        different payload fails loudly instead of silently rewriting research
        history.
        """
        if not signal_id:
            raise ValueError("signal_id must not be empty")
        if not isinstance(plan, ExitPlan):
            raise TypeError("plan must be an ExitPlan")
        if not plan.shadow:
            raise ValueError("shadow journal accepts shadow exit plans only")
        plan_id = f"{signal_id}:{plan.policy.value}:{plan.policy_version}"
        targets = [
            {
                "price": target.price,
                "target_type": target.target_type.value,
                "timeframe": target.timeframe,
                "allocation_fraction": target.allocation_fraction,
                "expected_r": target.expected_r,
                "source_reference": target.source_reference,
                "source_available_at": target.source_available_at.isoformat(),
            }
            for target in plan.targets
        ]
        targets_json = json.dumps(targets, sort_keys=True, separators=(",", ":"))
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO shadow_exit_plans (
                    id, signal_id, policy, policy_version, created_at,
                    targets_json, shadow
                ) VALUES (?,?,?,?,?,?,?)""",
                (
                    plan_id,
                    signal_id,
                    plan.policy.value,
                    plan.policy_version,
                    plan.created_at.isoformat(),
                    targets_json,
                    int(plan.shadow),
                ),
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    """SELECT signal_id, policy, policy_version, created_at,
                              targets_json, shadow
                       FROM shadow_exit_plans WHERE id=?""",
                    (plan_id,),
                ).fetchone()
                expected = (
                    signal_id,
                    plan.policy.value,
                    plan.policy_version,
                    plan.created_at.isoformat(),
                    targets_json,
                    int(plan.shadow),
                )
                actual = tuple(existing) if existing is not None else None
                if actual != expected:
                    raise ValueError(
                        "immutable shadow exit plan identity has conflicting payload"
                    )
            self.connection.commit()
        return plan_id, cursor.rowcount == 1

    def all_shadow_exit_plans(self, limit: int = 500) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            return list(
                self.connection.execute(
                    "SELECT * FROM shadow_exit_plans ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                )
            )

    def save_shadow_delivery_assessment(
        self,
        signal_id: str,
        signal: Any,
        assessment: OpportunityAssessment,
        *,
        dispatch_started_at: datetime,
        detection_latency_ms: float,
        quote_latency_ms: float,
    ) -> int:
        """Append one non-authoritative point-in-time delivery observation."""
        if not signal_id:
            raise ValueError("signal_id must not be empty")
        if not isinstance(assessment, OpportunityAssessment):
            raise TypeError("assessment must be an OpportunityAssessment")
        if detection_latency_ms < 0 or quote_latency_ms < 0:
            raise ValueError("delivery latencies must not be negative")
        with self._lock:
            cursor = self.connection.execute(
                """INSERT INTO shadow_delivery_assessments (
                    signal_id, setup_type, entry_policy, policy_version, stage,
                    reason_code, signal_created_at, dispatch_started_at,
                    evaluated_at, current_price, entry_distance_r, detection_latency_ms,
                    quote_latency_ms, valid_until, entry_touched_at, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                (
                    signal_id,
                    signal.setup_type,
                    signal.entry_policy.value,
                    assessment.policy_version,
                    assessment.stage.value,
                    assessment.reason_code.value,
                    signal.created_at.isoformat(),
                    dispatch_started_at.isoformat(),
                    assessment.evaluated_at.isoformat(),
                    assessment.current_price,
                    assessment.entry_distance_r,
                    float(detection_latency_ms),
                    float(quote_latency_ms),
                    assessment.valid_until.isoformat(),
                    assessment.entry_touched_at.isoformat()
                    if assessment.entry_touched_at else None,
                ),
            )
            self.connection.commit()
            return int(cursor.lastrowid)

    def all_shadow_delivery_assessments(
        self, limit: int = 500
    ) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            return list(
                self.connection.execute(
                    """SELECT * FROM shadow_delivery_assessments
                       ORDER BY evaluated_at DESC, id DESC LIMIT ?""",
                    (limit,),
                )
            )

    def save_htf_shadow_event(
        self,
        base_signal: TradeSignal,
        *,
        event_type: str,
        reason_code: str | None,
        decision_time: datetime,
        policy_version: str,
        confirmed_signal: TradeSignal | None = None,
        collection_quality: str = "LIVE",
    ) -> tuple[str, bool]:
        """Persist an idempotent, append-only HTF prospective lifecycle fact."""
        if not event_type or not policy_version:
            raise ValueError("HTF shadow event identity fields must not be empty")
        if decision_time.tzinfo is None or decision_time.utcoffset() is None:
            raise ValueError("decision_time must be timezone-aware")
        if collection_quality not in {"LIVE", "RECOVERED"}:
            raise ValueError("collection_quality must be LIVE or RECOVERED")
        base_id = trade_signal_id(base_signal)
        event_id = f"{base_id}:{event_type}:{decision_time.isoformat()}"
        payload = (
            event_id,
            base_id,
            base_signal.symbol,
            event_type,
            reason_code,
            decision_time.isoformat(),
            policy_version,
            base_signal.side.value,
            base_signal.created_at.isoformat(),
            base_signal.entry_price,
            base_signal.stop_loss,
            base_signal.take_profit,
            base_signal.risk_reward_ratio,
            trade_signal_id(confirmed_signal) if confirmed_signal else None,
            confirmed_signal.entry_price if confirmed_signal else None,
            confirmed_signal.risk_reward_ratio if confirmed_signal else None,
            collection_quality,
            1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO htf_shadow_events (
                    id, base_signal_id, symbol, event_type, reason_code,
                    decision_time, policy_version, side, base_created_at,
                    base_entry, stop_loss, take_profit, base_rr,
                    confirmed_signal_id, confirmed_entry, confirmed_rr,
                    collection_quality, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    """SELECT id, base_signal_id, symbol, event_type, reason_code,
                              decision_time, policy_version, side, base_created_at,
                              base_entry, stop_loss, take_profit, base_rr,
                              confirmed_signal_id, confirmed_entry, confirmed_rr,
                              collection_quality, shadow
                       FROM htf_shadow_events WHERE id=?""",
                    (event_id,),
                ).fetchone()
                if tuple(existing) != payload:
                    raise ValueError("immutable HTF shadow event has conflicting payload")
            self.connection.commit()
        return event_id, cursor.rowcount == 1

    def all_htf_shadow_events(self, limit: int = 500) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            return list(
                self.connection.execute(
                    """SELECT * FROM htf_shadow_events
                       ORDER BY decision_time DESC, id DESC LIMIT ?""",
                    (limit,),
                )
            )

    def active_htf_shadow_base_ids(self, symbol: str | None = None) -> set[str]:
        """Return armed candidates without any later terminal event."""
        where = "WHERE symbol=?" if symbol is not None else ""
        parameters = (symbol,) if symbol is not None else ()
        with self._lock:
            rows = self.connection.execute(
                f"""SELECT base_signal_id
                   FROM htf_shadow_events
                   {where}
                   GROUP BY base_signal_id
                   HAVING SUM(event_type='ARMED') > 0
                      AND SUM(event_type<>'ARMED') = 0""",
                parameters,
            )
            return {str(row[0]) for row in rows}

    def save_htf_shadow_quote_assessment(
        self,
        symbol: str,
        assessment: MarketDeliveryAssessment,
    ) -> tuple[str, bool]:
        """Persist one immutable fresh-quote observation for an HTF confirmation."""
        if not isinstance(assessment, MarketDeliveryAssessment):
            raise TypeError("assessment must be a MarketDeliveryAssessment")
        assessment_id = (
            f"{assessment.confirmation_signal_id}:{assessment.policy_version}"
        )
        payload = (
            assessment_id,
            assessment.base_signal_id,
            assessment.confirmation_signal_id,
            symbol,
            assessment.stage.value,
            assessment.reason_code.value,
            assessment.confirmation_at.isoformat(),
            assessment.evaluated_at.isoformat(),
            assessment.modeled_entry,
            assessment.current_price,
            assessment.adverse_entry_drift_r,
            assessment.live_rr,
            assessment.confirmation_age_ms,
            assessment.quote_latency_ms,
            assessment.policy_version,
            1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO htf_shadow_quote_assessments (
                    id, base_signal_id, confirmation_signal_id, symbol, stage,
                    reason_code, confirmation_at, evaluated_at, modeled_entry,
                    current_price, adverse_entry_drift_r, live_rr,
                    confirmation_age_ms, quote_latency_ms, policy_version, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    """SELECT id, base_signal_id, confirmation_signal_id, symbol,
                              stage, reason_code, confirmation_at, evaluated_at,
                              modeled_entry, current_price, adverse_entry_drift_r,
                              live_rr, confirmation_age_ms, quote_latency_ms,
                              policy_version, shadow
                       FROM htf_shadow_quote_assessments WHERE id=?""",
                    (assessment_id,),
                ).fetchone()
                if tuple(existing) != payload:
                    raise ValueError(
                        "immutable HTF quote assessment has conflicting payload"
                    )
            self.connection.commit()
        return assessment_id, cursor.rowcount == 1

    def save_htf_shadow_delivery_bundle(
        self,
        symbol: str,
        assessment: MarketDeliveryAssessment,
        plan: HTFShadowTradePlan | None,
        l1_snapshot: L1ExecutionSnapshot | None = None,
        depth_snapshot: DepthExecutionSnapshot | None = None,
        depth_estimates: tuple[BookWalkEstimate, ...] = (),
        paper_order_events: tuple[PaperOrderEvent, ...] = (),
        portfolio_decision: PortfolioRiskDecision | None = None,
        scheduling_decisions: tuple[ExecutionSchedulingDecision, ...] = (),
    ) -> tuple[bool, bool]:
        """Atomically persist a quote decision and its optional shadow trade.

        An actionable assessment must always have a plan. Non-actionable
        assessments must never create one. The transaction prevents a crash
        from leaving an actionable quote without its corresponding position.
        """
        from core.domain import OpportunityStage

        actionable = assessment.stage is OpportunityStage.ACTIONABLE
        if actionable != (plan is not None):
            raise ValueError("ACTIONABLE assessment and shadow plan must agree")
        if plan is not None:
            if plan.base_signal_id != assessment.base_signal_id:
                raise ValueError("plan base signal does not match assessment")
            if plan.confirmation_signal_id != assessment.confirmation_signal_id:
                raise ValueError("plan confirmation does not match assessment")
            if plan.symbol != symbol or plan.entry_price != assessment.current_price:
                raise ValueError("plan execution facts do not match assessment")
        if l1_snapshot is not None and l1_snapshot.symbol != symbol:
            raise ValueError("L1 snapshot symbol does not match assessment")
        if depth_snapshot is None and depth_estimates:
            raise ValueError("depth estimates require a depth snapshot")
        if depth_snapshot is not None and depth_snapshot.symbol != symbol:
            raise ValueError("depth snapshot symbol does not match assessment")
        if paper_order_events and plan is None:
            raise ValueError("paper order events require an actionable plan")
        if portfolio_decision is not None and (
            plan is None or portfolio_decision.trade_id != plan.trade_id
        ):
            raise ValueError("portfolio decision requires its shadow plan")
        if scheduling_decisions and plan is None:
            raise ValueError("scheduling decisions require an actionable plan")

        with self._lock:
            try:
                self.connection.execute("BEGIN IMMEDIATE")
                assessment_id = (
                    f"{assessment.confirmation_signal_id}:{assessment.policy_version}"
                )
                assessment_payload = (
                    assessment_id, assessment.base_signal_id,
                    assessment.confirmation_signal_id, symbol,
                    assessment.stage.value, assessment.reason_code.value,
                    assessment.confirmation_at.isoformat(),
                    assessment.evaluated_at.isoformat(), assessment.modeled_entry,
                    assessment.current_price, assessment.adverse_entry_drift_r,
                    assessment.live_rr, assessment.confirmation_age_ms,
                    assessment.quote_latency_ms, assessment.policy_version, 1,
                )
                assessment_cursor = self.connection.execute(
                    """INSERT OR IGNORE INTO htf_shadow_quote_assessments (
                        id, base_signal_id, confirmation_signal_id, symbol, stage,
                        reason_code, confirmation_at, evaluated_at, modeled_entry,
                        current_price, adverse_entry_drift_r, live_rr,
                        confirmation_age_ms, quote_latency_ms, policy_version, shadow
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    assessment_payload,
                )
                if assessment_cursor.rowcount != 1:
                    existing = self.connection.execute(
                        "SELECT * FROM htf_shadow_quote_assessments WHERE id=?",
                        (assessment_id,),
                    ).fetchone()
                    if tuple(existing) != assessment_payload:
                        raise ValueError("immutable HTF quote assessment conflicts")

                plan_inserted = False
                if l1_snapshot is not None:
                    snapshot_id = (
                        f"{assessment.confirmation_signal_id}:"
                        f"{assessment.policy_version}:l1-v{l1_snapshot.schema_version}"
                    )
                    snapshot_payload = (
                        snapshot_id, assessment.confirmation_signal_id,
                        l1_snapshot.symbol, l1_snapshot.venue,
                        l1_snapshot.captured_at.isoformat(),
                        l1_snapshot.book_event_at.isoformat(),
                        l1_snapshot.mark_event_at.isoformat(),
                        l1_snapshot.bid_price, l1_snapshot.bid_quantity,
                        l1_snapshot.ask_price, l1_snapshot.ask_quantity,
                        l1_snapshot.mid_price, l1_snapshot.spread,
                        l1_snapshot.spread_bps, l1_snapshot.mark_price,
                        l1_snapshot.index_price, l1_snapshot.funding_rate,
                        l1_snapshot.next_funding_at.isoformat(),
                        assessment.policy_version, l1_snapshot.schema_version, 1,
                    )
                    snapshot_cursor = self.connection.execute(
                        """INSERT OR IGNORE INTO htf_l1_execution_snapshots (
                            id, confirmation_signal_id, symbol, venue, captured_at,
                            book_event_at, mark_event_at, bid_price, bid_quantity,
                            ask_price, ask_quantity, mid_price, spread, spread_bps,
                            mark_price, index_price, funding_rate, next_funding_at,
                            policy_version, schema_version, shadow
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        snapshot_payload,
                    )
                    if snapshot_cursor.rowcount != 1:
                        existing = self.connection.execute(
                            "SELECT * FROM htf_l1_execution_snapshots WHERE id=?",
                            (snapshot_id,),
                        ).fetchone()
                        if tuple(existing) != snapshot_payload:
                            raise ValueError("immutable HTF L1 snapshot conflicts")
                if depth_snapshot is not None:
                    depth_id = (
                        f"{assessment.confirmation_signal_id}:"
                        f"{assessment.policy_version}:depth-v{depth_snapshot.schema_version}"
                    )
                    levels_json = lambda values: json.dumps(
                        [[level.price, level.quantity] for level in values],
                        separators=(",", ":"),
                    )
                    depth_payload = (
                        depth_id, assessment.confirmation_signal_id,
                        depth_snapshot.symbol, depth_snapshot.venue,
                        depth_snapshot.captured_at.isoformat(),
                        depth_snapshot.event_at.isoformat(),
                        depth_snapshot.transaction_at.isoformat(),
                        depth_snapshot.last_update_id,
                        levels_json(depth_snapshot.bids),
                        levels_json(depth_snapshot.asks),
                        depth_snapshot.requested_limit, assessment.policy_version,
                        depth_snapshot.schema_version, 1,
                    )
                    depth_cursor = self.connection.execute(
                        """INSERT OR IGNORE INTO htf_depth_execution_snapshots (
                            id, confirmation_signal_id, symbol, venue, captured_at,
                            event_at, transaction_at, last_update_id, bids_json,
                            asks_json, requested_limit, policy_version,
                            schema_version, shadow
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        depth_payload,
                    )
                    if depth_cursor.rowcount != 1:
                        existing = self.connection.execute(
                            "SELECT * FROM htf_depth_execution_snapshots WHERE id=?",
                            (depth_id,),
                        ).fetchone()
                        if tuple(existing) != depth_payload:
                            raise ValueError("immutable HTF depth snapshot conflicts")
                    for estimate in depth_estimates:
                        estimate_id = (
                            f"{depth_id}:{estimate.side.value}:"
                            f"{estimate.requested_quote_notional!r}"
                        )
                        estimate_payload = (
                            estimate_id, depth_id, estimate.side.value,
                            estimate.requested_quote_notional,
                            estimate.target_base_quantity,
                            estimate.filled_base_quantity, estimate.fill_fraction,
                            estimate.average_price, estimate.worst_price,
                            estimate.top_price, estimate.slippage_bps,
                            estimate.size_to_top_ratio, estimate.consumed_levels,
                            estimate.visible_quote_notional, 1,
                        )
                        estimate_cursor = self.connection.execute(
                            """INSERT OR IGNORE INTO htf_depth_book_walk_estimates (
                                id, snapshot_id, side, requested_quote_notional,
                                target_base_quantity, filled_base_quantity,
                                fill_fraction, average_price, worst_price, top_price,
                                slippage_bps, size_to_top_ratio, consumed_levels,
                                visible_quote_notional, shadow
                            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                            estimate_payload,
                        )
                        if estimate_cursor.rowcount != 1:
                            existing = self.connection.execute(
                                "SELECT * FROM htf_depth_book_walk_estimates WHERE id=?",
                                (estimate_id,),
                            ).fetchone()
                            if tuple(existing) != estimate_payload:
                                raise ValueError("immutable book-walk estimate conflicts")
                if plan is not None:
                    plan_payload = (
                        plan.trade_id, plan.base_signal_id,
                        plan.confirmation_signal_id, plan.symbol, plan.side.value,
                        plan.entry_price, plan.stop_loss, plan.take_profit,
                        plan.opened_at.isoformat(), plan.commission_rate,
                        plan.policy_version, 1,
                    )
                    plan_cursor = self.connection.execute(
                        """INSERT OR IGNORE INTO htf_shadow_trade_plans (
                            id, base_signal_id, confirmation_signal_id, symbol, side,
                            entry_price, stop_loss, take_profit, opened_at,
                            commission_rate, policy_version, shadow
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                        plan_payload,
                    )
                    plan_inserted = plan_cursor.rowcount == 1
                    if not plan_inserted:
                        existing = self.connection.execute(
                            "SELECT * FROM htf_shadow_trade_plans WHERE id=?",
                            (plan.trade_id,),
                        ).fetchone()
                        if tuple(existing) != plan_payload:
                            raise ValueError("immutable HTF shadow trade plan conflicts")
                for event in paper_order_events:
                    if event.trade_id != plan.trade_id or event.symbol != symbol:
                        raise ValueError("paper event does not match shadow plan")
                    event_id = f"{event.order_id}:{event.sequence}"
                    event_payload = (
                        event_id, event.order_id, event.sequence, event.trade_id,
                        event.confirmation_signal_id, event.symbol, event.side.value,
                        event.requested_quote_notional,
                        event.requested_base_quantity,
                        event.cumulative_filled_base_quantity,
                        event.average_fill_price, event.status.value,
                        event.reason_code.value, event.event_at.isoformat(),
                        event.depth_update_id, event.policy_version, 1,
                    )
                    event_cursor = self.connection.execute(
                        """INSERT OR IGNORE INTO paper_order_events (
                            id, order_id, sequence, trade_id,
                            confirmation_signal_id, symbol, side,
                            requested_quote_notional, requested_base_quantity,
                            cumulative_filled_base_quantity, average_fill_price,
                            status, reason_code, event_at, depth_update_id,
                            policy_version, shadow
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        event_payload,
                    )
                    if event_cursor.rowcount != 1:
                        existing = self.connection.execute(
                            "SELECT * FROM paper_order_events WHERE id=?", (event_id,)
                        ).fetchone()
                        if tuple(existing) != event_payload:
                            raise ValueError("immutable paper order event conflicts")
                if portfolio_decision is not None:
                    decision_id = (
                        f"{portfolio_decision.trade_id}:"
                        f"{portfolio_decision.policy_version}"
                    )
                    decision_payload = (
                        decision_id, portfolio_decision.trade_id,
                        portfolio_decision.symbol, portfolio_decision.side.value,
                        portfolio_decision.cluster,
                        portfolio_decision.decision_at.isoformat(),
                        portfolio_decision.verdict.value,
                        portfolio_decision.reason_code.value,
                        portfolio_decision.proposed_risk_r,
                        portfolio_decision.total_risk_before_r,
                        portfolio_decision.directional_risk_before_r,
                        portfolio_decision.cluster_risk_before_r,
                        portfolio_decision.symbol_risk_before_r,
                        portfolio_decision.max_total_risk_r,
                        portfolio_decision.max_directional_risk_r,
                        portfolio_decision.max_cluster_risk_r,
                        portfolio_decision.max_symbol_risk_r,
                        portfolio_decision.policy_version, 1,
                    )
                    decision_cursor = self.connection.execute(
                        """INSERT OR IGNORE INTO portfolio_risk_decisions (
                            id, trade_id, symbol, side, cluster_name, decision_at,
                            verdict, reason_code, proposed_risk_r,
                            total_risk_before_r, directional_risk_before_r,
                            cluster_risk_before_r, symbol_risk_before_r,
                            max_total_risk_r, max_directional_risk_r,
                            max_cluster_risk_r, max_symbol_risk_r,
                            policy_version, shadow
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        decision_payload,
                    )
                    if decision_cursor.rowcount != 1:
                        existing = self.connection.execute(
                            "SELECT * FROM portfolio_risk_decisions WHERE id=?",
                            (decision_id,),
                        ).fetchone()
                        if tuple(existing) != decision_payload:
                            raise ValueError("immutable portfolio decision conflicts")
                for decision in scheduling_decisions:
                    if decision.trade_id != plan.trade_id or decision.symbol != symbol:
                        raise ValueError("scheduling decision does not match plan")
                    scheduling_id = (
                        f"{decision.trade_id}:{decision.reference_notional!r}:"
                        f"{decision.policy_version}"
                    )
                    scheduling_payload = (
                        scheduling_id, decision.trade_id,
                        decision.confirmation_signal_id, decision.symbol,
                        decision.side.value, decision.reference_notional,
                        decision.decision_at.isoformat(), decision.verdict.value,
                        decision.reason_code.value, decision.visible_fill_fraction,
                        decision.size_to_top_ratio, decision.consumed_levels,
                        decision.estimated_slippage_bps,
                        decision.max_direct_top_ratio,
                        decision.max_direct_levels,
                        decision.max_direct_slippage_bps,
                        decision.policy_version, 1,
                    )
                    scheduling_cursor = self.connection.execute(
                        """INSERT OR IGNORE INTO execution_scheduling_decisions (
                            id, trade_id, confirmation_signal_id, symbol, side,
                            reference_notional, decision_at, verdict, reason_code,
                            visible_fill_fraction, size_to_top_ratio,
                            consumed_levels, estimated_slippage_bps,
                            max_direct_top_ratio, max_direct_levels,
                            max_direct_slippage_bps, policy_version, shadow
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        scheduling_payload,
                    )
                    if scheduling_cursor.rowcount != 1:
                        existing = self.connection.execute(
                            "SELECT * FROM execution_scheduling_decisions WHERE id=?",
                            (scheduling_id,),
                        ).fetchone()
                        if tuple(existing) != scheduling_payload:
                            raise ValueError("immutable scheduling decision conflicts")
                self.connection.commit()
                return assessment_cursor.rowcount == 1, plan_inserted
            except BaseException:
                self.connection.rollback()
                raise

    def all_htf_l1_execution_snapshots(
        self, limit: int = 500
    ) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM htf_l1_execution_snapshots
                   ORDER BY captured_at DESC, id DESC LIMIT ?""",
                (limit,),
            ))

    def all_paper_order_events(self, limit: int = 5000) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 20000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM paper_order_events
                   ORDER BY event_at DESC, order_id, sequence LIMIT ?""", (limit,)
            ))

    def open_portfolio_exposures(self) -> tuple[PortfolioExposure, ...]:
        """Return approved paper theses with any observed executable fill."""
        from core.domain import SignalSide

        with self._lock:
            rows = self.connection.execute(
                """SELECT d.trade_id, d.symbol, d.side, d.cluster_name,
                          d.proposed_risk_r
                   FROM portfolio_risk_decisions d
                   WHERE d.verdict='APPROVE'
                     AND EXISTS (
                         SELECT 1 FROM paper_order_events e
                         WHERE e.trade_id=d.trade_id
                           AND e.cumulative_filled_base_quantity>0
                     )
                     AND NOT EXISTS (
                         SELECT 1 FROM htf_shadow_trade_observations o
                         WHERE o.trade_id=d.trade_id AND o.outcome<>'OPEN'
                     )
                   ORDER BY d.decision_at, d.trade_id"""
            )
            return tuple(
                PortfolioExposure(
                    trade_id=row["trade_id"], symbol=row["symbol"],
                    side=SignalSide(row["side"]), cluster=row["cluster_name"],
                    risk_r=float(row["proposed_risk_r"]),
                )
                for row in rows
            )

    def all_portfolio_risk_decisions(self, limit: int = 5000) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 20000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM portfolio_risk_decisions
                   ORDER BY decision_at DESC, id DESC LIMIT ?""", (limit,)
            ))

    def all_execution_scheduling_decisions(
        self, limit: int = 5000
    ) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 20000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM execution_scheduling_decisions
                   ORDER BY decision_at DESC, reference_notional LIMIT ?""",
                (limit,),
            ))

    def save_collection_data_gap(
        self, gap: CollectionDataGap
    ) -> tuple[str, bool]:
        """Persist one immutable closed-bar collection gap and recovery result."""
        if not isinstance(gap, CollectionDataGap):
            raise TypeError("gap must be a CollectionDataGap")
        gap_id = (
            f"{gap.symbol}:{gap.timeframe}:{gap.missing_from.isoformat()}:"
            f"{gap.missing_to.isoformat()}:{gap.policy_version}"
        )
        payload = (
            gap_id, gap.symbol, gap.timeframe, gap.missing_from.isoformat(),
            gap.missing_to.isoformat(), gap.detected_at.isoformat(),
            gap.expected_bars, gap.recovered_bars, gap.status.value,
            gap.policy_version, 1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO collector_data_gaps (
                    id, symbol, timeframe, missing_from, missing_to, detected_at,
                    expected_bars, recovered_bars, status, policy_version, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    "SELECT * FROM collector_data_gaps WHERE id=?", (gap_id,)
                ).fetchone()
                if tuple(existing) != payload:
                    raise ValueError("immutable collection gap has conflicting payload")
            self.connection.commit()
        return gap_id, cursor.rowcount == 1

    def all_collection_data_gaps(self, limit: int = 5000) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 20000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM collector_data_gaps
                   ORDER BY detected_at DESC, symbol LIMIT ?""", (limit,)
            ))

    def save_portfolio_return_observation(
        self, observation: PortfolioReturnObservation
    ) -> tuple[str, bool]:
        """Persist one idempotent forward return fact without decision authority."""
        if not isinstance(observation, PortfolioReturnObservation):
            raise TypeError("observation must be a PortfolioReturnObservation")
        observation_id = observation.observation_id
        payload = (
            observation_id, observation.cohort_id, observation.venue,
            observation.symbol, observation.timeframe,
            observation.event_time.isoformat(), observation.available_at.isoformat(),
            observation.observed_at.isoformat(), observation.previous_close,
            observation.close, observation.return_fraction,
            observation.quality.value, observation.policy_version, 1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO portfolio_return_observations (
                    id, cohort_id, venue, symbol, timeframe, event_time,
                    available_at, observed_at, previous_close, close,
                    return_fraction, quality, policy_version, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    "SELECT * FROM portfolio_return_observations WHERE id=?",
                    (observation_id,),
                ).fetchone()
                stable_existing = tuple(existing[index] for index in (
                    0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13
                ))
                stable_payload = tuple(payload[index] for index in (
                    0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 13
                ))
                if stable_existing != stable_payload:
                    raise ValueError("immutable portfolio return observation conflicts")
            self.connection.commit()
        return observation_id, cursor.rowcount == 1

    def all_portfolio_return_observations(
        self, limit: int = 20000
    ) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 200000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM portfolio_return_observations
                   ORDER BY event_time, symbol LIMIT ?""", (limit,)
            ))

    def latest_portfolio_return_observations(
        self, cohort_ids: tuple[str, ...]
    ) -> list[sqlite3.Row]:
        """Return the latest persisted checkpoint for each cohort/symbol stream."""
        if not cohort_ids:
            return []
        placeholders = ",".join("?" for _ in cohort_ids)
        query = f"""SELECT observations.*
                    FROM portfolio_return_observations AS observations
                    JOIN (
                        SELECT cohort_id, symbol, timeframe, MAX(event_time) AS event_time
                        FROM portfolio_return_observations
                        WHERE cohort_id IN ({placeholders})
                        GROUP BY cohort_id, symbol, timeframe
                    ) AS latest
                    ON observations.cohort_id=latest.cohort_id
                    AND observations.symbol=latest.symbol
                    AND observations.timeframe=latest.timeframe
                    AND observations.event_time=latest.event_time
                    ORDER BY observations.cohort_id, observations.symbol"""
        with self._lock:
            return list(self.connection.execute(query, cohort_ids))

    def all_htf_depth_execution_snapshots(self, limit: int = 500) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM htf_depth_execution_snapshots
                   ORDER BY captured_at DESC, id DESC LIMIT ?""", (limit,)
            ))

    def all_htf_depth_book_walk_estimates(self, limit: int = 5000) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 20000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM htf_depth_book_walk_estimates
                   ORDER BY snapshot_id DESC, side, requested_quote_notional LIMIT ?""",
                (limit,),
            ))

    def htf_cost_stress_context_rows(self, trade_id: str) -> list[sqlite3.Row]:
        """Return paired entry/exit-side depth facts for one frozen trade."""
        with self._lock:
            return list(self.connection.execute(
                """SELECT l.spread_bps, l.funding_rate, l.next_funding_at,
                          entry_walk.requested_quote_notional,
                          entry_walk.slippage_bps AS entry_slippage_bps,
                          exit_walk.slippage_bps AS exit_slippage_bps,
                          MIN(entry_walk.fill_fraction, exit_walk.fill_fraction)
                              AS visible_fill_fraction
                   FROM htf_shadow_trade_plans p
                   JOIN htf_l1_execution_snapshots l
                     ON l.confirmation_signal_id=p.confirmation_signal_id
                   JOIN htf_depth_execution_snapshots d
                     ON d.confirmation_signal_id=p.confirmation_signal_id
                   JOIN htf_depth_book_walk_estimates entry_walk
                     ON entry_walk.snapshot_id=d.id AND entry_walk.side=p.side
                   JOIN htf_depth_book_walk_estimates exit_walk
                     ON exit_walk.snapshot_id=d.id
                    AND exit_walk.side=CASE p.side WHEN 'BUY' THEN 'SELL' ELSE 'BUY' END
                    AND exit_walk.requested_quote_notional=entry_walk.requested_quote_notional
                   WHERE p.id=?
                   ORDER BY entry_walk.requested_quote_notional""",
                (trade_id,),
            ))

    def save_htf_cost_stress_result(
        self, result: CostStressResult
    ) -> tuple[str, bool]:
        if not isinstance(result, CostStressResult):
            raise TypeError("result must be a CostStressResult")
        result_id = (
            f"{result.trade_id}:{result.observed_at.isoformat()}:"
            f"{result.reference_notional!r}:{result.multiplier}:"
            f"{result.policy_version}"
        )
        payload = (
            result_id, result.trade_id, result.observed_at.isoformat(),
            result.reference_notional, result.multiplier, result.status.value,
            result.visible_fill_fraction, result.funding_events, result.gross_r,
            result.commission_r, result.spread_r, result.slippage_r,
            result.funding_r, result.net_r, result.policy_version, 1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO htf_cost_stress_results (
                    id, trade_id, observed_at, reference_notional, multiplier,
                    status, visible_fill_fraction, funding_events, gross_r,
                    commission_r, spread_r, slippage_r, funding_r, net_r,
                    policy_version, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    "SELECT * FROM htf_cost_stress_results WHERE id=?", (result_id,)
                ).fetchone()
                if tuple(existing) != payload:
                    raise ValueError("immutable HTF cost-stress result conflicts")
            self.connection.commit()
        return result_id, cursor.rowcount == 1

    def all_htf_cost_stress_results(self, limit: int = 5000) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 20000))
        with self._lock:
            return list(self.connection.execute(
                """SELECT * FROM htf_cost_stress_results
                   ORDER BY observed_at DESC, reference_notional, multiplier LIMIT ?""",
                (limit,),
            ))

    def closed_htf_shadow_trade_states(self) -> list[sqlite3.Row]:
        """Return terminal plans/observations for idempotent stress recovery."""
        with self._lock:
            return list(self.connection.execute(
                """SELECT p.*,
                          o.observed_at AS terminal_observed_at,
                          o.outcome AS terminal_outcome,
                          o.mfe_r AS terminal_mfe_r,
                          o.mae_r AS terminal_mae_r,
                          o.gross_r AS terminal_gross_r,
                          o.fees_r AS terminal_fees_r,
                          o.net_r AS terminal_net_r
                   FROM htf_shadow_trade_plans p
                   JOIN htf_shadow_trade_observations o ON o.trade_id=p.id
                   WHERE o.outcome<>'OPEN'
                   ORDER BY o.observed_at"""
            ))

    def htf_shadow_reconciliation_issues(self) -> list[sqlite3.Row]:
        """Return durable gaps without mutating historical research facts."""
        with self._lock:
            return list(self.connection.execute(
                """SELECT 'ACTIONABLE_WITHOUT_PLAN' AS reason_code,
                          q.confirmation_signal_id, q.evaluated_at
                   FROM htf_shadow_quote_assessments q
                   LEFT JOIN htf_shadow_trade_plans p
                     ON p.confirmation_signal_id=q.confirmation_signal_id
                   WHERE q.stage='ACTIONABLE' AND p.id IS NULL
                   UNION ALL
                   SELECT 'CONFIRMATION_WITHOUT_QUOTE' AS reason_code,
                          e.confirmed_signal_id, e.decision_time
                   FROM htf_shadow_events e
                   LEFT JOIN htf_shadow_quote_assessments q
                     ON q.confirmation_signal_id=e.confirmed_signal_id
                   WHERE e.event_type='CONFIRMED'
                     AND e.collection_quality<>'RECOVERED'
                     AND e.confirmed_signal_id IS NOT NULL AND q.id IS NULL
                   ORDER BY 3"""
            ))

    def all_htf_shadow_quote_assessments(
        self, limit: int = 500
    ) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            return list(
                self.connection.execute(
                    """SELECT * FROM htf_shadow_quote_assessments
                       ORDER BY evaluated_at DESC, id DESC LIMIT ?""",
                    (limit,),
                )
            )

    def save_htf_shadow_trade_plan(
        self, plan: HTFShadowTradePlan
    ) -> tuple[str, bool]:
        if not isinstance(plan, HTFShadowTradePlan):
            raise TypeError("plan must be an HTFShadowTradePlan")
        payload = (
            plan.trade_id,
            plan.base_signal_id,
            plan.confirmation_signal_id,
            plan.symbol,
            plan.side.value,
            plan.entry_price,
            plan.stop_loss,
            plan.take_profit,
            plan.opened_at.isoformat(),
            plan.commission_rate,
            plan.policy_version,
            1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO htf_shadow_trade_plans (
                    id, base_signal_id, confirmation_signal_id, symbol, side,
                    entry_price, stop_loss, take_profit, opened_at,
                    commission_rate, policy_version, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    "SELECT * FROM htf_shadow_trade_plans WHERE id=?",
                    (plan.trade_id,),
                ).fetchone()
                if tuple(existing) != payload:
                    raise ValueError("immutable HTF shadow trade plan conflicts")
            self.connection.commit()
        return plan.trade_id, cursor.rowcount == 1

    def save_htf_shadow_trade_observation(
        self, observation: HTFShadowTradeObservation
    ) -> tuple[str, bool]:
        if not isinstance(observation, HTFShadowTradeObservation):
            raise TypeError("observation must be an HTFShadowTradeObservation")
        observation_id = f"{observation.trade_id}:{observation.observed_at.isoformat()}"
        payload = (
            observation_id,
            observation.trade_id,
            observation.observed_at.isoformat(),
            observation.outcome.value,
            observation.mfe_r,
            observation.mae_r,
            observation.gross_r,
            observation.fees_r,
            observation.net_r,
            1,
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO htf_shadow_trade_observations (
                    id, trade_id, observed_at, outcome, mfe_r, mae_r,
                    gross_r, fees_r, net_r, shadow
                ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                payload,
            )
            if cursor.rowcount != 1:
                existing = self.connection.execute(
                    "SELECT * FROM htf_shadow_trade_observations WHERE id=?",
                    (observation_id,),
                ).fetchone()
                if tuple(existing) != payload:
                    raise ValueError("immutable HTF shadow observation conflicts")
            self.connection.commit()
        return observation_id, cursor.rowcount == 1

    def open_htf_shadow_trade_states(self) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self.connection.execute(
                    """SELECT p.*,
                              COALESCE(MAX(o.mfe_r), 0.0) AS current_mfe_r,
                              COALESCE(MAX(o.mae_r), 0.0) AS current_mae_r
                       FROM htf_shadow_trade_plans p
                       LEFT JOIN htf_shadow_trade_observations o
                         ON o.trade_id=p.id
                       GROUP BY p.id
                       HAVING SUM(CASE WHEN o.outcome IS NOT NULL
                                           AND o.outcome<>'OPEN' THEN 1 ELSE 0 END)=0
                       ORDER BY p.opened_at"""
                )
            )

    def all_htf_shadow_trade_observations(
        self, limit: int = 1000
    ) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 10000))
        with self._lock:
            return list(
                self.connection.execute(
                    """SELECT * FROM htf_shadow_trade_observations
                       ORDER BY observed_at DESC, id DESC LIMIT ?""",
                    (limit,),
                )
            )

    def metrics(self) -> dict[str, float | int]:
        with self._lock:
            total, wins, losses = self.connection.execute(
                """SELECT COUNT(*), SUM(status='WIN'), SUM(status='LOSS')
                   FROM signals"""
            ).fetchone()
        total = int(total or 0)
        wins = int(wins or 0)
        losses = int(losses or 0)
        resolved = wins + losses
        return {
            "total_trades": resolved,
            "winning_trades": wins,
            "losing_trades": losses,
            "win_rate": wins / resolved if resolved else 0.0,
            "journal_signals": total,
        }

    def forward_shadow_report(self) -> dict[str, Any]:
        """Return the deterministic observation-only HTF forward report."""
        from adapters.forward_shadow_report import build_forward_shadow_report

        with self._lock:
            return build_forward_shadow_report(self.connection)

    def close(self) -> None:
        with self._lock:
            self.connection.close()
