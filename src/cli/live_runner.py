"""Minimal live closed-bar runner wiring adapters to the deterministic engines."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
from functools import partial
import json
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from math import isfinite
import os
import sys
from time import perf_counter
from pathlib import Path
from typing import List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from adapters.live_streamer import BinanceKlineStreamer
from adapters.binance_client import (
    configure_public_request_telemetry,
    fetch_current_price,
    fetch_historical_candles,
    fetch_historical_candles_between,
    fetch_depth_execution_snapshot,
    fetch_l1_execution_snapshot,
    fetch_price_steps,
)
from adapters.telegram_notifier import TelegramNotifier
from adapters.public_request_resilience import SerializedRecoveryQueue
from data.aggregation import TimeframeAggregator
from engine.imbalance import FVGDetector, OrderBlockDetector
from engine.liquidity import LiquiditySweepDetector
from engine.liquidity import LiquidityLifecycleManager, LiquidityPoolDetector
from engine.strategy import (
    HTFPlaybookClassifier,
    HTFSwingStrategyEngine,
    MarketConfirmationDeliveryPolicy,
    OpportunityDeliveryPolicy,
    PO3StrategyEngine,
    RetraceRejectionConfirmer,
)
from features import PDArrayQualityAnnotator, ParticipationAnnotator
from engine.strategy import MultiTimeframeConfluenceEngine
from engine.strategy import LiquidityTargetSelector
from engine.structure import StructureBreakDetector, SwingDetector
from core.domain import (
    Candlestick,
    CollectionDataGap,
    CollectionGapStatus,
    CostStressContext,
    EntryConfirmationStatus,
    HTFShadowTradePlan,
    HTFShadowTradeObservation,
    OpportunityStage,
    PortfolioRiskVerdict,
    PortfolioReturnObservation,
    PortfolioReturnQuality,
    ShadowTradeOutcome,
    SignalSide,
    StrategyMetadataObservation,
    StrategyMetadataQuality,
    StrategyEvaluationObservation,
    StrategyEvaluationQuality,
    StrategyEvaluationStatus,
    trade_signal_id,
)
from engine.backtest import ExecutionCostStressEngine, ProspectiveShadowTradeObserver
from adapters.database import SQLiteTradeJournal
from adapters.process_lock import SingleInstanceLock
from engine.journal import OutcomeChecker
from execution import LargeOrderSchedulingPolicy, PaperMarketOrderSimulator
from risk import (
    CostAwareEntryThresholdPolicy,
    ExecutionCostFeasibilityGuard,
    StructuralStopGuard,
    PortfolioRiskPolicy,
)
from cli.main import load_candles

logger = logging.getLogger(__name__)


class LiveRunner:
    def __init__(
        self,
        streamer: BinanceKlineStreamer,
        notifier: TelegramNotifier,
        *,
        require_htf_alignment: bool = False,
        min_rr: float = 1.5,
        min_stop_ticks: float = 3.0,
        assumed_commission_rate: float = 0.0004,
        assumed_slippage_pct: float = 0.0,
        max_stop_cost_r: float = 1.0,
        min_net_reward_r: float = 1.0,
        price_steps: dict[str, Decimal] | None = None,
        risk_pct: float = 0.005,
        htf_interval: str = "1h",
        journal=None,
        quote_fetcher=fetch_current_price,
        l1_snapshot_fetcher=None,
        depth_snapshot_fetcher=None,
        depth_reference_notionals: tuple[float, ...] = (),
        cost_stress_multipliers: tuple[int, ...] = (1, 2, 3),
        cost_stress_funding_interval_hours: float = 8.0,
        cost_stress_policy_version: str = "exp0022-cost-stress-v1",
        paper_execution_policy_version: str = "exp0022-paper-market-ioc-v1",
        paper_execution_enabled: bool = True,
        portfolio_risk_config: dict | None = None,
        portfolio_dependence_config: dict | None = None,
        scheduling_config: dict | None = None,
        strategy_metadata_config: dict | None = None,
        strategy_evaluation_config: dict | None = None,
        delivery_shadow_max_entry_distance_r: float = 0.25,
        delivery_shadow_validity_hours: float = 24.0,
        htf_shadow_config: dict | None = None,
        market_delivery_config: dict | None = None,
        htf_shadow_only: bool = False,
        recovery_queue_max_pending: int | None = None,
    ) -> None:
        if not isfinite(min_rr) or min_rr < 1.5:
            raise ValueError("min_rr must be at least 1.5")
        if not 0.0 < risk_pct <= 1.0:
            raise ValueError("risk_pct must be in (0, 1]")
        if htf_interval not in {"1h", "4h", "1d"}:
            raise ValueError("unsupported htf_interval")
        self.streamer = streamer
        self.notifier = notifier
        self.require_htf_alignment = require_htf_alignment
        self.min_rr = min_rr
        self.min_stop_ticks = min_stop_ticks
        self.price_steps = {str(key).upper(): Decimal(str(value)) for key, value in (price_steps or {}).items()}
        self.stop_guard = StructuralStopGuard(str(min_stop_ticks))
        self.cost_guard = ExecutionCostFeasibilityGuard(
            commission_rate=assumed_commission_rate,
            slippage_rate=assumed_slippage_pct,
            max_stop_cost_r=max_stop_cost_r,
            min_net_reward_r=min_net_reward_r,
        )
        self.risk_pct = risk_pct
        self.htf_interval = htf_interval
        self.journal = journal
        if not isinstance(htf_shadow_only, bool):
            raise TypeError("htf_shadow_only must be a bool")
        self.htf_shadow_only = htf_shadow_only
        self.recovery_queue = (
            SerializedRecoveryQueue(recovery_queue_max_pending)
            if recovery_queue_max_pending is not None
            else None
        )
        self.quote_fetcher = quote_fetcher
        self.l1_snapshot_fetcher = l1_snapshot_fetcher
        self.depth_snapshot_fetcher = depth_snapshot_fetcher
        self.depth_reference_notionals = tuple(depth_reference_notionals)
        self.delivery_shadow_policy = OpportunityDeliveryPolicy(
            max_entry_distance_r=delivery_shadow_max_entry_distance_r,
            validity_window=timedelta(hours=delivery_shadow_validity_hours),
            policy_version="exp0022-delivery-shadow-v1",
        )
        htf = htf_shadow_config or {
            "min_rr": 1.5,
            "min_displacement_body_fraction": 0.6,
            "min_break_extension_fraction": 0.1,
            "max_mss_delay_hours": 24,
            "max_entry_delay_hours": 48,
            "daily_context_is_hard_gate": False,
            "min_sweep_reclaim_ratio": 0.5,
            "confirmation_validity_hours": 24,
            "confirmation_min_rr": 1.5,
            "commission_rate": "0.0004",
            "slippage_rate": "0",
            "max_stop_cost_r": "0.50",
            "min_net_reward_r": "1.0",
            "min_gross_reward_r": "1.5",
            "universe_symbols": list(self.streamer.symbols),
        }
        self.htf_shadow_strategy = HTFSwingStrategyEngine(
            min_rr=htf["min_rr"],
            min_displacement_body_fraction=htf["min_displacement_body_fraction"],
            min_break_extension_fraction=htf["min_break_extension_fraction"],
            max_mss_delay=timedelta(hours=htf["max_mss_delay_hours"]),
            max_entry_delay=timedelta(hours=htf["max_entry_delay_hours"]),
            daily_context_is_hard_gate=htf["daily_context_is_hard_gate"],
            min_sweep_reclaim_ratio=htf["min_sweep_reclaim_ratio"],
            policy_version="exp0022-htf-strong-reclaim-v1",
        )
        self.htf_shadow_confirmer = RetraceRejectionConfirmer(
            validity_window=timedelta(hours=htf["confirmation_validity_hours"]),
            min_rr=htf["confirmation_min_rr"],
            policy_version="exp0022-h1-retrace-rejection-v1",
        )
        self.htf_shadow_economics = CostAwareEntryThresholdPolicy(
            commission_rate=htf["commission_rate"],
            slippage_rate=htf["slippage_rate"],
            max_stop_cost_r=htf["max_stop_cost_r"],
            min_net_reward_r=htf["min_net_reward_r"],
            min_gross_reward_r=htf["min_gross_reward_r"],
            policy_version="exp0022-entry-economics-v1",
        )
        self.htf_shadow_commission_rate = float(htf["commission_rate"])
        self.htf_shadow_armed: dict[str, object] = {}
        self._htf_shadow_seen: set[str] = set()
        self.htf_shadow_symbols = {
            str(symbol).upper() for symbol in htf["universe_symbols"]
        }
        self.htf_shadow_hourly_by_symbol: dict[str, list[Candlestick]] = {}
        metadata = strategy_metadata_config or {"enabled": False}
        if not isinstance(metadata, dict):
            raise TypeError("strategy_metadata_config must be an object")
        self.strategy_metadata_enabled = bool(metadata.get("enabled", False))
        self.strategy_metadata_policy_version = str(
            metadata.get("policy_version", "exp0033-forward-strategy-metadata-v1")
        )
        self.strategy_metadata_cohort_id = str(
            metadata.get("cohort_id", "UNREGISTERED")
        )
        registered_text = str(metadata.get("registered_at", "1970-01-01T00:00:00Z"))
        self.strategy_metadata_registered_at = datetime.fromisoformat(
            registered_text.replace("Z", "+00:00")
        )
        if self.strategy_metadata_enabled and (
            metadata.get("schema_version") != 1
            or metadata.get("authority") != "OBSERVATION_ONLY"
            or self.strategy_metadata_cohort_id == "UNREGISTERED"
            or not self.strategy_metadata_policy_version
            or self.strategy_metadata_registered_at.utcoffset() != timedelta(0)
        ):
            raise ValueError("strategy metadata observation config is invalid")
        self.strategy_metadata_pd_annotator = PDArrayQualityAnnotator()
        self.strategy_metadata_participation_annotator = ParticipationAnnotator()
        self.strategy_metadata_playbook_classifier = HTFPlaybookClassifier()
        evaluation = strategy_evaluation_config or {"enabled": False}
        if not isinstance(evaluation, dict):
            raise TypeError("strategy_evaluation_config must be an object")
        self.strategy_evaluation_enabled = bool(evaluation.get("enabled", False))
        self.strategy_evaluation_cohort_id = str(
            evaluation.get("cohort_id", "UNREGISTERED")
        )
        self.strategy_evaluation_policy_version = str(
            evaluation.get("policy_version", "exp0037-strategy-liveness-v1")
        )
        if self.strategy_evaluation_enabled and (
            not self.strategy_evaluation_cohort_id
            or self.strategy_evaluation_cohort_id == "UNREGISTERED"
            or not self.strategy_evaluation_policy_version
        ):
            raise ValueError("strategy evaluation observation config is invalid")
        self.htf_shadow_provenance: dict[str, object] = {}
        market_delivery = market_delivery_config or {
            "max_adverse_entry_drift_r": 0.1,
            "max_confirmation_age_seconds": 60.0,
            "min_live_rr": 1.5,
            "policy_version": "exp0022-market-delivery-v1",
        }
        self.htf_market_delivery_policy = MarketConfirmationDeliveryPolicy(
            max_adverse_entry_drift_r=market_delivery["max_adverse_entry_drift_r"],
            max_confirmation_age=timedelta(
                seconds=market_delivery["max_confirmation_age_seconds"]
            ),
            min_live_rr=market_delivery["min_live_rr"],
            policy_version=market_delivery["policy_version"],
        )
        self.htf_quote_assessments: dict[str, object] = {}
        self._htf_quote_tasks: set[asyncio.Task] = set()
        self.htf_shadow_trade_observer = ProspectiveShadowTradeObserver()
        self.htf_cost_stress_multipliers = tuple(cost_stress_multipliers)
        if self.htf_cost_stress_multipliers != (1, 2, 3):
            raise ValueError("cost stress multipliers must be (1, 2, 3)")
        self.htf_cost_stress_engine = ExecutionCostStressEngine(
            cost_stress_policy_version,
            timedelta(hours=cost_stress_funding_interval_hours),
        )
        self.paper_execution = PaperMarketOrderSimulator(
            paper_execution_policy_version
        )
        self.paper_execution_enabled = bool(paper_execution_enabled)
        portfolio = portfolio_risk_config or {
            "policy_version": "portfolio-inventory-shadow-v1",
            "proposed_risk_r": 1.0,
            "max_total_open_risk_r": 3.0,
            "max_same_direction_open_risk_r": 2.0,
            "max_cluster_open_risk_r": 2.0,
            "max_symbol_open_risk_r": 1.0,
            "symbol_clusters": {
                symbol: "CRYPTO_USDM_MAJOR_BETA" for symbol in self.streamer.symbols
            },
        }
        self.portfolio_risk_policy = PortfolioRiskPolicy(
            symbol_clusters=portfolio["symbol_clusters"],
            proposed_risk_r=portfolio["proposed_risk_r"],
            max_total_risk_r=portfolio["max_total_open_risk_r"],
            max_directional_risk_r=portfolio["max_same_direction_open_risk_r"],
            max_cluster_risk_r=portfolio["max_cluster_open_risk_r"],
            max_symbol_risk_r=portfolio["max_symbol_open_risk_r"],
            policy_version=portfolio["policy_version"],
        )
        dependence = portfolio_dependence_config or {"enabled": False}
        self.portfolio_dependence_enabled = bool(dependence.get("enabled", False))
        self.portfolio_dependence_cohort_id = str(
            dependence.get("cohort_id", "UNREGISTERED")
        )
        self.portfolio_dependence_venue = str(
            dependence.get("venue", "BINANCE_USDM")
        )
        self.portfolio_dependence_timeframe = str(
            dependence.get("timeframe", "1h")
        )
        self.portfolio_dependence_policy_version = str(
            dependence.get("policy_version", "portfolio-dependence-observation-v1")
        )
        if self.portfolio_dependence_enabled and (
            self.portfolio_dependence_cohort_id == "UNREGISTERED"
            or self.portfolio_dependence_timeframe != "1h"
            or not self.portfolio_dependence_policy_version
        ):
            raise ValueError("portfolio dependence observation config is invalid")
        raw_memberships = dependence.get("cohort_memberships")
        if raw_memberships is None:
            raw_memberships = [{
                "cohort_id": self.portfolio_dependence_cohort_id,
                "symbols": list(self.streamer.symbols),
            }]
        if not isinstance(raw_memberships, list) or not raw_memberships:
            raise ValueError("portfolio cohort memberships must be a non-empty list")
        runtime_symbols = set(self.streamer.symbols)
        memberships: dict[str, list[str]] = {
            symbol: [] for symbol in self.streamer.symbols
        }
        for membership in raw_memberships:
            if not isinstance(membership, dict):
                raise ValueError("portfolio cohort membership must be an object")
            cohort_id = str(membership.get("cohort_id", ""))
            symbols = tuple(str(item).upper() for item in membership.get("symbols", ()))
            if not cohort_id or not symbols or not set(symbols).issubset(runtime_symbols):
                raise ValueError("portfolio cohort membership is invalid")
            for symbol in symbols:
                if cohort_id in memberships[symbol]:
                    raise ValueError("duplicate symbol/cohort membership")
                memberships[symbol].append(cohort_id)
        self.portfolio_dependence_cohorts_by_symbol = {
            symbol: tuple(cohort_ids)
            for symbol, cohort_ids in memberships.items()
        }
        self._portfolio_decision_lock = asyncio.Lock()
        scheduling = scheduling_config or {
            "enabled": True,
            "policy_version": "large-order-scheduling-shadow-v1",
            "max_direct_top_level_ratio": 0.25,
            "max_direct_levels": 2,
            "max_direct_slippage_bps": 2.0,
        }
        self.scheduling_enabled = bool(scheduling.get("enabled", False))
        self.scheduling_policy = LargeOrderSchedulingPolicy(
            max_direct_top_ratio=scheduling["max_direct_top_level_ratio"],
            max_direct_levels=scheduling["max_direct_levels"],
            max_direct_slippage_bps=scheduling["max_direct_slippage_bps"],
            policy_version=scheduling["policy_version"],
        )
        self.htf_shadow_positions: dict[str, tuple[HTFShadowTradePlan, float, float]] = {}
        self._htf_shadow_positions_restored = False
        self.outcome_checker = OutcomeChecker(journal) if journal is not None else None
        self.candles_by_symbol: dict[str, List[Candlestick]] = {}
        self.swing_detector = SwingDetector()
        self.break_detector = StructureBreakDetector()
        self.sweep_detector = LiquiditySweepDetector()
        self.pool_detector = LiquidityPoolDetector()
        self.pool_lifecycle = LiquidityLifecycleManager()
        self.fvg_detector = FVGDetector()
        self.ob_detector = OrderBlockDetector()
        self.strategy_by_symbol: dict[str, PO3StrategyEngine] = {}
        self.target_selector = LiquidityTargetSelector()
        self.confluence = MultiTimeframeConfluenceEngine(self.htf_interval)
        self.confluence_engine = self.confluence
        self.aggregator = TimeframeAggregator()
        self._notified: set[tuple] = set()
        self.signal_history = []
        self.signal_contexts: dict[tuple, dict] = {}
        self.notification_statuses: dict[tuple, dict] = {}
        self.shadow_exit_plans: dict[tuple, object] = {}
        self.shadow_delivery_assessments: dict[tuple, object] = {}
        self.startup_notifications: list[tuple[object, str]] = []
        self._notification_tasks: set[asyncio.Task] = set()
        self.scan_logs: list[dict] = []
        self.active_positions_by_symbol: dict[str, int] = {}
        self.metrics: dict = {}
        self.diagnostics: dict = {
            "runner_mode": "HTF_SHADOW_ONLY" if htf_shadow_only else "LIVE_LEGACY_WITH_HTF_SHADOW",
            "closed_candles": 0,
            "symbols_with_data": 0,
            "swings": 0,
            "sweeps": 0,
            "mss": 0,
            "fvgs": 0,
            "signals": 0,
            "warmup_candles": 0,
            "warmup_symbols": 0,
            "raw_candidates": 0,
            "rr_rejected": 0,
            "stop_rejected": 0,
            "cost_rejected": 0,
            "duplicate_suppressed": 0,
            "stale_suppressed": 0,
            "htf_filtered": 0,
            "telegram_sent": 0,
            "telegram_failed": 0,
            "telegram_uncertain": 0,
            "shadow_exit_plans": 0,
            "shadow_exit_plan_failures": 0,
            "shadow_delivery_assessments": 0,
            "shadow_delivery_failures": 0,
            "htf_shadow_armed": 0,
            "htf_shadow_confirmed": 0,
            "htf_shadow_terminal": 0,
            "htf_shadow_failures": 0,
            "strategy_metadata_observations": 0,
            "strategy_metadata_failures": 0,
            "strategy_evaluation_observations": 0,
            "strategy_evaluation_failures": 0,
            "htf_quote_actionable": 0,
            "htf_quote_missed": 0,
            "htf_quote_invalidated": 0,
            "htf_quote_expired": 0,
            "htf_quote_failures": 0,
            "htf_l1_snapshots": 0,
            "htf_l1_failures": 0,
            "htf_depth_snapshots": 0,
            "htf_depth_failures": 0,
            "htf_cost_stress_rows": 0,
            "htf_cost_stress_failures": 0,
            "paper_order_events": 0,
            "paper_order_failures": 0,
            "portfolio_risk_approved": 0,
            "portfolio_risk_vetoed": 0,
            "portfolio_risk_failures": 0,
            "scheduling_direct_market": 0,
            "scheduling_twap_candidate": 0,
            "scheduling_depth_veto": 0,
            "scheduling_failures": 0,
            "htf_shadow_trades_opened": 0,
            "htf_shadow_trades_closed": 0,
            "htf_shadow_trade_ambiguities": 0,
            "htf_shadow_trade_failures": 0,
            "collector_gaps": 0,
            "collector_gap_expected_bars": 0,
            "collector_gap_recovered_bars": 0,
            "portfolio_return_observations": 0,
            "portfolio_return_observation_failures": 0,
            "last_detection_latency_ms": 0.0,
            "last_delivery_latency_ms": 0.0,
        }
        self._diagnostics_by_symbol: dict[str, dict[str, int]] = {}
        self.recent_sweeps: list[dict] = []
        self.last_scan_at = None
        self.warmup_completed_at = None
        self.running = False

    @property
    def symbols(self) -> tuple[str, ...]:
        return tuple(self.streamer.symbols)

    async def warm_up(self, limit: int = 100, concurrency: int = 8) -> None:
        """Hydrate each symbol with closed REST bars without creating signals."""
        semaphore = asyncio.Semaphore(concurrency)

        async def load(symbol: str) -> tuple[str, list[Candlestick], str | None]:
            try:
                async with semaphore:
                    candles = await asyncio.to_thread(
                        fetch_historical_candles,
                        symbol,
                        self.streamer.interval,
                        limit=limit,
                    )
                    if candles and self.recovery_queue is None:
                        await self._bridge_htf_shadow_history(symbol, candles[0])
                return symbol, candles, None
            except Exception as exc:  # one failed market must not block all others
                return symbol, [], f"{type(exc).__name__}: {exc}"

        logger.info(
            "Historical warm-up started: %d symbol(s), %d closed bars requested",
            len(self.symbols),
            limit,
        )
        results = list(await asyncio.gather(*(load(symbol) for symbol in self.symbols)))
        if self.recovery_queue is not None:
            by_symbol = {symbol: index for index, (symbol, _, _) in enumerate(results)}
            self.recovery_queue.enqueue(
                symbol for symbol, candles, error in results if candles and error is None
            )
            while (symbol := self.recovery_queue.pop()) is not None:
                index = by_symbol[symbol]
                _, candles, error = results[index]
                if error is not None or not candles:
                    continue
                try:
                    await self._bridge_htf_shadow_history(symbol, candles[0])
                except Exception as exc:
                    results[index] = (
                        symbol,
                        [],
                        f"{type(exc).__name__}: {exc}",
                    )
        failures = 0
        for symbol, candles, error in results:
            if error:
                failures += 1
                self.scan_logs.append(
                    {
                        "symbol": symbol,
                        "available_at": datetime.now(timezone.utc).isoformat(),
                        "level": "ERROR",
                        "message": f"Warm-up error: {error}",
                    }
                )
                continue
            self.candles_by_symbol[symbol] = candles
            self._merge_htf_shadow_source(symbol, candles)
            self._update_diagnostics_for_symbol(symbol, candles)

        warmed = sum(bool(items) for items in self.candles_by_symbol.values())
        total = sum(len(items) for items in self.candles_by_symbol.values())
        if self.htf_shadow_only and failures:
            logger.error(
                "Historical warm-up failed closed: %d/%d symbols unavailable",
                failures,
                len(self.symbols),
            )
            raise RuntimeError(
                f"HTF shadow warm-up incomplete: failures={failures}"
            )
        self.warmup_completed_at = datetime.now(timezone.utc)
        self.scan_logs.append(
            {
                "symbol": "SYSTEM",
                "available_at": self.warmup_completed_at.isoformat(),
                "level": "INFO",
                "message": (
                    f"Historical warm-up complete; symbols={warmed} "
                    f"closed_candles={total} failures={failures}"
                ),
            }
        )
        logger.info(
            "Historical warm-up complete: %d/%d symbols, %d closed candles, %d failures",
            warmed,
            len(self.symbols),
            total,
            failures,
        )

    async def _bridge_htf_shadow_history(
        self, symbol: str, recent_first: Candlestick
    ) -> None:
        """Fill the causal gap between pinned HTF history and live warm-up."""
        if symbol not in self.htf_shadow_symbols or recent_first.timeframe != "1h":
            return
        existing = self.htf_shadow_hourly_by_symbol.get(symbol, [])
        if not existing:
            return
        duration = self._interval_duration("1h")
        start_at = existing[-1].event_time + duration
        if start_at >= recent_first.event_time:
            return
        expected = int((recent_first.event_time - start_at) / duration)
        bridge = await asyncio.to_thread(
            fetch_historical_candles_between,
            symbol,
            "1h",
            start_at=start_at,
            end_at=recent_first.event_time,
        )
        contiguous: list[Candlestick] = []
        expected_time = start_at
        for item in bridge:
            if item.event_time != expected_time:
                break
            contiguous.append(item)
            expected_time += duration
        if len(contiguous) != expected:
            raise ValueError(
                "HTF history bridge incomplete: "
                f"expected={expected} recovered={len(contiguous)}"
            )
        self._merge_htf_shadow_source(symbol, contiguous)
        observed_at = datetime.now(timezone.utc)
        self.scan_logs.append({
            "symbol": symbol,
            "available_at": observed_at.isoformat(),
            "level": "INFO",
            "message": (
                "HTF history bridge recovered; stage=DATA_RECONCILIATION "
                f"expected={expected} recovered={len(contiguous)} quality=RECOVERED"
            ),
        })
        logger.info(
            "%s HTF history bridge recovered; expected=%d recovered=%d",
            symbol,
            expected,
            len(contiguous),
        )

    def seed_htf_shadow_history(self, root: Path, manifest_path: Path) -> None:
        """Load the pinned causal 1H history without touching live decisions."""
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        datasets = manifest.get("datasets")
        if not isinstance(datasets, dict):
            raise ValueError("HTF shadow manifest must contain datasets")
        required = self.htf_shadow_symbols.intersection(self.symbols)
        missing = required.difference(datasets)
        extra = set(datasets).difference(required)
        if missing or extra:
            details = []
            if missing:
                details.append(f"missing={','.join(sorted(missing))}")
            if extra:
                details.append(f"extra={','.join(sorted(extra))}")
            raise ValueError(
                "HTF shadow manifest/runtime universe mismatch: " + " ".join(details)
            )
        for symbol, dataset in datasets.items():
            if symbol not in self.htf_shadow_symbols or symbol not in self.symbols:
                continue
            path = root / dataset["path"]
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != dataset["sha256"]:
                raise ValueError(f"HTF shadow dataset hash differs: {symbol}")
            self.htf_shadow_hourly_by_symbol[symbol] = load_candles(
                path, symbol=symbol, timeframe="1h"
            )

    def _merge_htf_shadow_source(
        self, symbol: str, candles: list[Candlestick]
    ) -> None:
        if symbol not in self.htf_shadow_symbols or not candles:
            return
        if candles[0].timeframe == "1h":
            hourly = candles
        elif candles[0].timeframe == "15m":
            hourly = self.aggregator.aggregate_candles(candles, "1h")
        else:
            return
        existing = self.htf_shadow_hourly_by_symbol.get(symbol, [])
        merged = {item.event_time: item for item in existing}
        merged.update({item.event_time: item for item in hourly})
        self.htf_shadow_hourly_by_symbol[symbol] = sorted(
            merged.values(), key=lambda item: item.event_time
        )

    @staticmethod
    def _interval_duration(interval: str) -> timedelta:
        durations = {
            "15m": timedelta(minutes=15),
            "1h": timedelta(hours=1),
            "4h": timedelta(hours=4),
            "1d": timedelta(days=1),
        }
        try:
            return durations[interval]
        except KeyError as exc:
            raise ValueError("unsupported interval") from exc

    async def _recover_closed_bar_gap(
        self, incoming: Candlestick
    ) -> list[Candlestick]:
        """Recover a closed-bar gap without pretending it was observed live."""
        candles = self.candles_by_symbol.get(incoming.symbol, [])
        if not candles:
            return []
        previous = candles[-1]
        duration = self._interval_duration(incoming.timeframe)
        distance = incoming.event_time - previous.event_time
        expected_bars = int(distance / duration) - 1
        if expected_bars <= 0:
            return []

        detected_at = datetime.now(timezone.utc)
        recovered: list[Candlestick] = []
        error: str | None = None
        try:
            fetched = await asyncio.to_thread(
                fetch_historical_candles,
                incoming.symbol,
                incoming.timeframe,
                limit=min(expected_bars + 2, 1500),
                now=incoming.available_at,
            )
            by_time = {
                item.event_time: item
                for item in fetched
                if previous.event_time < item.event_time < incoming.event_time
            }
            expected_time = previous.event_time + duration
            while expected_time < incoming.event_time:
                item = by_time.get(expected_time)
                if item is None:
                    break
                recovered.append(item)
                expected_time += duration
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"

        recovered_count = len(recovered)
        status = (
            CollectionGapStatus.FULLY_RECOVERED
            if recovered_count == expected_bars
            else CollectionGapStatus.UNRECOVERED
            if recovered_count == 0
            else CollectionGapStatus.PARTIALLY_RECOVERED
        )
        gap = CollectionDataGap(
            symbol=incoming.symbol,
            timeframe=incoming.timeframe,
            missing_from=previous.available_at + duration,
            missing_to=incoming.available_at - duration,
            detected_at=detected_at,
            expected_bars=expected_bars,
            recovered_bars=recovered_count,
            status=status,
        )
        if self.journal:
            await asyncio.to_thread(self.journal.save_collection_data_gap, gap)
        self.diagnostics["collector_gaps"] = int(
            self.diagnostics.get("collector_gaps", 0)
        ) + 1
        self.diagnostics["collector_gap_expected_bars"] = int(
            self.diagnostics.get("collector_gap_expected_bars", 0)
        ) + expected_bars
        self.diagnostics["collector_gap_recovered_bars"] = int(
            self.diagnostics.get("collector_gap_recovered_bars", 0)
        ) + recovered_count
        message = (
            "Closed-bar collection gap; stage=DATA_RECONCILIATION "
            f"status={status.value} expected={expected_bars} "
            f"recovered={recovered_count}"
        )
        if error:
            message += f" error={error}"
        self.scan_logs.append({
            "symbol": incoming.symbol,
            "available_at": detected_at.isoformat(),
            "level": "WARNING",
            "message": message,
        })
        logger.warning("%s %s", incoming.symbol, message)
        return recovered

    def _record_portfolio_return_observation(
        self,
        candle: Candlestick,
        previous: Candlestick | None,
        *,
        recovery_mode: bool,
        cohort_ids: tuple[str, ...] | None = None,
    ) -> None:
        """Persist forward returns as metadata without changing any veto."""
        if (
            not self.portfolio_dependence_enabled
            or self.journal is None
            or previous is None
            or candle.timeframe != self.portfolio_dependence_timeframe
        ):
            return
        try:
            if (
                previous.symbol != candle.symbol
                or previous.timeframe != candle.timeframe
                or previous.event_time >= candle.event_time
            ):
                raise ValueError("previous candle is not a causal same-stream predecessor")
            selected_cohorts = (
                cohort_ids
                if cohort_ids is not None
                else self.portfolio_dependence_cohorts_by_symbol.get(
                    candle.symbol, ()
                )
            )
            for cohort_id in selected_cohorts:
                observation = PortfolioReturnObservation(
                    cohort_id=cohort_id,
                    venue=self.portfolio_dependence_venue,
                    symbol=candle.symbol,
                    timeframe=candle.timeframe,
                    event_time=candle.event_time,
                    available_at=candle.available_at,
                    observed_at=max(datetime.now(timezone.utc), candle.available_at),
                    previous_close=previous.close,
                    close=candle.close,
                    return_fraction=candle.close / previous.close - 1.0,
                    quality=(
                        PortfolioReturnQuality.RECOVERED
                        if recovery_mode else PortfolioReturnQuality.LIVE
                    ),
                    policy_version=self.portfolio_dependence_policy_version,
                )
                _observation_id, inserted = (
                    self.journal.save_portfolio_return_observation(observation)
                )
                if inserted:
                    self.diagnostics["portfolio_return_observations"] += 1
        except Exception as exc:
            self.diagnostics["portfolio_return_observation_failures"] += 1
            logger.warning(
                "Portfolio return observation failed without affecting %s: %s",
                candle.symbol,
                exc,
            )

    def _recover_startup_closed_bars(self) -> None:
        """Replay post-checkpoint warm-up bars as recovered, never as live facts."""
        if not self.portfolio_dependence_enabled or self.journal is None:
            return
        cohort_ids = tuple(sorted({
            cohort_id
            for memberships in self.portfolio_dependence_cohorts_by_symbol.values()
            for cohort_id in memberships
        }))
        checkpoints = self.journal.latest_portfolio_return_observations(cohort_ids)
        latest_by_symbol = {}
        for row in checkpoints:
            if row["timeframe"] != self.portfolio_dependence_timeframe:
                continue
            current = latest_by_symbol.get(row["symbol"])
            if current is None or row["event_time"] > current["event_time"]:
                latest_by_symbol[row["symbol"]] = row

            candles = self.candles_by_symbol.get(row["symbol"], [])
            checkpoint_time = datetime.fromisoformat(row["event_time"])
            checkpoint_index = next(
                (
                    index
                    for index, item in enumerate(candles)
                    if item.event_time == checkpoint_time
                ),
                None,
            )
            if checkpoint_index is None:
                continue
            previous = candles[checkpoint_index]
            duration = self._interval_duration(self.portfolio_dependence_timeframe)
            expected_time = checkpoint_time + duration
            for item in candles[checkpoint_index + 1:]:
                if item.event_time != expected_time:
                    break
                self._record_portfolio_return_observation(
                    item,
                    previous,
                    recovery_mode=True,
                    cohort_ids=(row["cohort_id"],),
                )
                previous = item
                expected_time += duration

        detected_at = datetime.now(timezone.utc)
        for symbol, checkpoint in latest_by_symbol.items():
            candles = self.candles_by_symbol.get(symbol, [])
            checkpoint_time = datetime.fromisoformat(checkpoint["event_time"])
            checkpoint_index = next(
                (
                    index
                    for index, item in enumerate(candles)
                    if item.event_time == checkpoint_time
                ),
                None,
            )
            duration = self._interval_duration(self.portfolio_dependence_timeframe)
            if checkpoint_index is None:
                if candles and candles[-1].event_time > checkpoint_time:
                    latest = candles[-1]
                    expected_bars = int(
                        (latest.event_time - checkpoint_time) / duration
                    )
                    gap = CollectionDataGap(
                        symbol=symbol,
                        timeframe=self.portfolio_dependence_timeframe,
                        missing_from=(
                            datetime.fromisoformat(checkpoint["available_at"])
                            + duration
                        ),
                        missing_to=latest.available_at,
                        detected_at=detected_at,
                        expected_bars=expected_bars,
                        recovered_bars=0,
                        status=CollectionGapStatus.UNRECOVERED,
                    )
                    self.journal.save_collection_data_gap(gap)
                    self.diagnostics["collector_gaps"] = int(
                        self.diagnostics.get("collector_gaps", 0)
                    ) + 1
                    self.diagnostics["collector_gap_expected_bars"] = int(
                        self.diagnostics.get("collector_gap_expected_bars", 0)
                    ) + expected_bars
                    logger.warning(
                        "%s Startup gap exceeds warm-up history; "
                        "status=UNRECOVERED expected=%d recovered=0",
                        symbol,
                        expected_bars,
                    )
                continue
            if checkpoint_index == len(candles) - 1:
                continue
            latest = candles[-1]
            expected_bars = int((latest.event_time - checkpoint_time) / duration)
            if expected_bars <= 0:
                continue
            by_time = {item.event_time: item for item in candles[checkpoint_index + 1:]}
            recovered: list[Candlestick] = []
            expected_time = checkpoint_time + duration
            while expected_time <= latest.event_time:
                item = by_time.get(expected_time)
                if item is None:
                    break
                recovered.append(item)
                expected_time += duration

            for item in recovered:
                self.last_scan_at = item.available_at
                self._update_htf_prospective_shadow(item, recovery_mode=True)

            recovered_count = len(recovered)
            status = (
                CollectionGapStatus.FULLY_RECOVERED
                if recovered_count == expected_bars
                else CollectionGapStatus.UNRECOVERED
                if recovered_count == 0
                else CollectionGapStatus.PARTIALLY_RECOVERED
            )
            gap = CollectionDataGap(
                symbol=symbol,
                timeframe=self.portfolio_dependence_timeframe,
                missing_from=datetime.fromisoformat(checkpoint["available_at"]) + duration,
                missing_to=latest.available_at,
                detected_at=detected_at,
                expected_bars=expected_bars,
                recovered_bars=recovered_count,
                status=status,
            )
            self.journal.save_collection_data_gap(gap)
            self.diagnostics["collector_gaps"] = int(
                self.diagnostics.get("collector_gaps", 0)
            ) + 1
            self.diagnostics["collector_gap_expected_bars"] = int(
                self.diagnostics.get("collector_gap_expected_bars", 0)
            ) + expected_bars
            self.diagnostics["collector_gap_recovered_bars"] = int(
                self.diagnostics.get("collector_gap_recovered_bars", 0)
            ) + recovered_count
            logger.warning(
                "%s Startup closed-bar recovery; status=%s expected=%d recovered=%d",
                symbol,
                status.value,
                expected_bars,
                recovered_count,
            )

    def _update_diagnostics_for_symbol(
        self, symbol: str, candles: list[Candlestick]
    ) -> tuple[list, list, list, list, list]:
        swings = self.swing_detector.detect_swings(candles)
        breaks = self.break_detector.detect_breaks(candles, swings)
        sweeps = self.sweep_detector.detect_sweeps(candles, [], swings)
        as_of = candles[-1].available_at if candles else None
        fvgs = self.fvg_detector.detect_fvgs(candles, as_of=as_of)
        obs = self.ob_detector.detect_order_blocks(candles, breaks, as_of=as_of)
        self._diagnostics_by_symbol[symbol] = {
            "swings": len(swings),
            "sweeps": len(sweeps),
            "mss": sum(event.break_type.value == "MSS" for event in breaks),
            "fvgs": len(fvgs),
        }
        warmup_candles = sum(len(items) for items in self.candles_by_symbol.values())
        warmup_symbols = sum(bool(items) for items in self.candles_by_symbol.values())
        # Operational counters are append-only runtime facts.  Recomputing the
        # market diagnostics must not discard counters that are maintained by
        # collection, execution, portfolio, or delivery paths.
        updated = dict(self.diagnostics)
        updated.update({
            "closed_candles": warmup_candles,
            "symbols_with_data": warmup_symbols,
            "swings": sum(item["swings"] for item in self._diagnostics_by_symbol.values()),
            "sweeps": sum(item["sweeps"] for item in self._diagnostics_by_symbol.values()),
            "mss": sum(item["mss"] for item in self._diagnostics_by_symbol.values()),
            "fvgs": sum(item["fvgs"] for item in self._diagnostics_by_symbol.values()),
            "signals": len(self.signal_history),
            "warmup_candles": warmup_candles,
            "warmup_symbols": warmup_symbols,
        })
        self.diagnostics = updated
        return swings, breaks, sweeps, fvgs, obs

    def _score_with_htf(
        self,
        signals: list,
        candles: list[Candlestick],
        as_of: datetime,
    ) -> list:
        if not signals:
            return []
        try:
            try:
                htf_candles = self.aggregator.aggregate_candles(
                    candles, self.htf_interval
                )
            except ValueError:
                htf_candles = []
        except ValueError:
            htf_candles = []
        htf_swings = self.swing_detector.detect_swings(htf_candles)
        htf_breaks = self.break_detector.detect_breaks(htf_candles, htf_swings)
        htf_fvgs = self.fvg_detector.detect_fvgs(htf_candles, as_of=as_of)
        htf_obs = self.ob_detector.detect_order_blocks(
            htf_candles, htf_breaks, as_of=as_of
        )
        return self.confluence.filter_and_score_signals(
            signals,
            htf_candles,
            htf_swings,
            htf_fvgs,
            htf_obs,
            require_htf_alignment=self.require_htf_alignment,
            as_of=as_of,
        )

    @staticmethod
    def _current_bar_signals(signals: list, available_at: datetime) -> list:
        """Suppress historical candidates rediscovered after a restart/warm-up."""
        return [signal for signal in signals if signal.created_at == available_at]

    @staticmethod
    def _signal_key(signal) -> tuple:
        return (
            signal.symbol,
            signal.timeframe,
            signal.side.value,
            signal.created_at,
            signal.setup_type,
        )

    def _remember_signal_context(self, signal, sweeps, breaks, fvgs) -> None:
        bullish = signal.side.value == "BUY"
        expected_sweep = "SSL_SWEEP" if bullish else "BSL_SWEEP"
        expected_direction = "BULLISH" if bullish else "BEARISH"
        sweep = next(
            (
                item
                for item in reversed(sweeps)
                if item.sweep_type.value == expected_sweep
                and item.confirmed_at <= signal.created_at
            ),
            None,
        )
        mss = next(
            (
                item
                for item in reversed(breaks)
                if item.break_type.value == "MSS"
                and item.direction.value == expected_direction
                and item.confirmed_at <= signal.created_at
            ),
            None,
        )
        fvg = next(
            (
                item
                for item in reversed(fvgs)
                if item.fvg_type.value == expected_direction
                and item.created_at <= signal.created_at
            ),
            None,
        )
        self.signal_contexts[self._signal_key(signal)] = {
            "sweep_type": sweep.sweep_type.value if sweep else None,
            "sweep_level": sweep.swept_level_price if sweep else None,
            "sweep_confirmed_at": sweep.confirmed_at.isoformat() if sweep else None,
            "mss_direction": mss.direction.value if mss else None,
            "mss_confirmed_at": mss.confirmed_at.isoformat() if mss else None,
            "fvg_type": fvg.fvg_type.value if fvg else None,
            "fvg_bottom": fvg.bottom_price if fvg else None,
            "fvg_top": fvg.top_price if fvg else None,
            "fvg_status": fvg.status.value if fvg else None,
        }

    def _record_shadow_exit_plan(
        self,
        signal,
        signal_id: str,
        *,
        candles: list[Candlestick],
        swings: list,
        fvgs: list,
    ) -> None:
        """Record target research without participating in live authority."""
        try:
            pools = self.pool_lifecycle.update_pool_states(
                self.pool_detector.detect_pools(swings, as_of=signal.created_at),
                candles,
                as_of=signal.created_at,
            )
            htf_candles = self.aggregator.aggregate_candles(
                candles, self.htf_interval
            )
            htf_swings = self.swing_detector.detect_swings(htf_candles)
            shadow_plan = self.target_selector.select(
                signal,
                swings=swings,
                pools=pools,
                fvgs=fvgs,
                htf_swings=htf_swings,
                as_of=signal.created_at,
            )
            key = self._signal_key(signal)
            self.shadow_exit_plans[key] = shadow_plan
            self.diagnostics["shadow_exit_plans"] += 1
            persisted = None
            if self.journal:
                _plan_id, persisted = self.journal.save_shadow_exit_plan(
                    signal_id, shadow_plan
                )
            targets = ",".join(
                f"{target.target_type.value}@{target.price:.8f}"
                for target in shadow_plan.targets
            )
            persistence = (
                "inserted" if persisted else "already_present"
                if persisted is not None else "memory_only"
            )
            self.scan_logs.append({
                "symbol": signal.symbol,
                "available_at": signal.created_at.isoformat(),
                "level": "INFO",
                "message": (
                    "Shadow exit plan recorded; stage=TARGET_RESEARCH "
                    f"policy={shadow_plan.policy.value} "
                    f"persistence={persistence} targets={targets}"
                ),
            })
        except Exception as exc:
            self.diagnostics["shadow_exit_plan_failures"] += 1
            self.scan_logs.append({
                "symbol": signal.symbol,
                "available_at": signal.created_at.isoformat(),
                "level": "WARNING",
                "message": (
                    "Shadow exit plan unavailable; stage=TARGET_RESEARCH "
                    f"reason=SHADOW_PLAN_ERROR error={type(exc).__name__}"
                ),
            })
            logger.warning(
                "Shadow exit plan failed without affecting %s: %s",
                signal.symbol,
                exc,
            )

    async def _capture_shadow_delivery_assessment(
        self,
        signal,
        signal_id: str,
        dispatch_started_at: datetime,
    ) -> None:
        """Observe dispatch freshness without changing notification authority."""
        quote_started = perf_counter()
        try:
            current_price = await asyncio.to_thread(
                self.quote_fetcher, signal.symbol
            )
            quote_latency_ms = (perf_counter() - quote_started) * 1000.0
            evaluated_at = datetime.now(timezone.utc)
            assessment = self.delivery_shadow_policy.assess(
                signal,
                list(self.candles_by_symbol.get(signal.symbol, ())),
                current_price=current_price,
                evaluated_at=evaluated_at,
            )
            self.shadow_delivery_assessments[self._signal_key(signal)] = assessment
            self.diagnostics["shadow_delivery_assessments"] = int(
                self.diagnostics.get("shadow_delivery_assessments", 0)
            ) + 1
            detection_latency_ms = max(
                0.0,
                (dispatch_started_at - signal.created_at).total_seconds() * 1000.0,
            )
            if self.journal:
                await asyncio.to_thread(
                    self.journal.save_shadow_delivery_assessment,
                    signal_id,
                    signal,
                    assessment,
                    dispatch_started_at=dispatch_started_at,
                    detection_latency_ms=detection_latency_ms,
                    quote_latency_ms=quote_latency_ms,
                )
            self.scan_logs.append({
                "symbol": signal.symbol,
                "available_at": evaluated_at.isoformat(),
                "level": "INFO",
                "message": (
                    "Shadow delivery assessed; stage=DELIVERY_RESEARCH "
                    f"lifecycle={assessment.stage.value} "
                    f"reason={assessment.reason_code.value} "
                    f"distance_r={assessment.entry_distance_r:.4f} "
                    f"quote_latency_ms={quote_latency_ms:.1f} "
                    f"policy={assessment.policy_version}"
                ),
            })
        except Exception as exc:
            self.diagnostics["shadow_delivery_failures"] = int(
                self.diagnostics.get("shadow_delivery_failures", 0)
            ) + 1
            self.scan_logs.append({
                "symbol": signal.symbol,
                "available_at": datetime.now(timezone.utc).isoformat(),
                "level": "WARNING",
                "message": (
                    "Shadow delivery unavailable; stage=DELIVERY_RESEARCH "
                    f"reason=SHADOW_ASSESSMENT_ERROR error={type(exc).__name__}"
                ),
            })
            logger.warning(
                "Shadow delivery assessment failed without affecting %s: %s",
                signal.symbol,
                exc,
            )

    def _save_htf_shadow_event(
        self,
        base_signal,
        *,
        event_type: str,
        reason_code: str | None,
        decision_time: datetime,
        confirmed_signal=None,
        recovery_mode: bool = False,
    ) -> None:
        if self.journal:
            self.journal.save_htf_shadow_event(
                base_signal,
                event_type=event_type,
                reason_code=reason_code,
                decision_time=decision_time,
                policy_version="exp0022-prospective-shadow-v1",
                confirmed_signal=confirmed_signal,
                collection_quality="RECOVERED" if recovery_mode else "LIVE",
            )
        self.scan_logs.append({
            "symbol": base_signal.symbol,
            "available_at": decision_time.isoformat(),
            "level": "INFO",
            "message": (
                "HTF prospective shadow event; stage=HTF_SHADOW "
                f"event={event_type} reason={reason_code or 'NONE'} "
                f"collection={'RECOVERED' if recovery_mode else 'LIVE'} "
                "policy=exp0022-prospective-shadow-v1"
            ),
        })

    def _record_strategy_metadata(
        self,
        base_signal,
        confirmed_signal,
        hourly,
        *,
        recovery_mode: bool,
    ) -> None:
        """Record causal research labels without changing any decision."""
        if (
            not self.strategy_metadata_enabled
            or confirmed_signal.created_at < self.strategy_metadata_registered_at
        ):
            return
        try:
            base_signal_id = trade_signal_id(base_signal)
            provenance = self.htf_shadow_provenance.get(base_signal_id)
            if provenance is None:
                raise LookupError("base signal provenance is unavailable")
            eligible_hourly = [
                item for item in hourly
                if item.available_at <= confirmed_signal.created_at
            ]
            daily = self.aggregator.aggregate_candles(eligible_hourly, "1d")
            four_hour = self.aggregator.aggregate_candles(eligible_hourly, "4h")
            if not daily or not four_hour:
                raise LookupError("metadata timeframe context is unavailable")
            daily_swings = self.swing_detector.detect_swings(daily)
            fvgs = self.fvg_detector.detect_fvgs(
                eligible_hourly, as_of=confirmed_signal.created_at
            )
            pd_array = self.strategy_metadata_pd_annotator.observe(
                base_signal,
                confirmed_signal,
                eligible_hourly,
                daily_swings,
                fvgs,
                [],
                [],
            )
            participation = self.strategy_metadata_participation_annotator.observe(
                base_signal,
                confirmed_signal,
                four_hour,
                eligible_hourly,
                provenance,
            )
            playbook = self.strategy_metadata_playbook_classifier.classify(
                base_signal, provenance
            )
            observation = StrategyMetadataObservation(
                cohort_id=self.strategy_metadata_cohort_id,
                symbol=confirmed_signal.symbol,
                observed_at=confirmed_signal.created_at,
                quality=(
                    StrategyMetadataQuality.RECOVERED
                    if recovery_mode else StrategyMetadataQuality.LIVE
                ),
                playbook=playbook,
                pd_array=pd_array,
                participation=participation,
                policy_version=self.strategy_metadata_policy_version,
            )
            if self.journal:
                _observation_id, inserted = self.journal.save_htf_strategy_metadata(
                    observation
                )
                if inserted:
                    self.diagnostics["strategy_metadata_observations"] += 1
            self.scan_logs.append({
                "symbol": confirmed_signal.symbol,
                "available_at": confirmed_signal.created_at.isoformat(),
                "level": "INFO",
                "message": (
                    "Forward strategy metadata recorded; stage=STRATEGY_RESEARCH "
                    f"playbook={playbook.family.value} "
                    f"value={pd_array.daily_value_location.value} "
                    f"fvg_body={pd_array.fvg_body_band.value} "
                    f"h1_rvol={participation.confirmation_1h_band.value} "
                    f"quality={observation.quality.value}"
                ),
            })
        except Exception as exc:
            self.diagnostics["strategy_metadata_failures"] += 1
            logger.warning(
                "Strategy metadata failed without affecting %s: %s",
                confirmed_signal.symbol,
                exc,
            )

    async def _capture_htf_confirmation_quote(
        self,
        base_signal,
        confirmed_signal,
    ) -> None:
        quote_started = perf_counter()
        try:
            quote_task = asyncio.create_task(asyncio.to_thread(
                self.quote_fetcher, confirmed_signal.symbol
            ))
            l1_task = (
                asyncio.create_task(asyncio.to_thread(
                    self.l1_snapshot_fetcher, confirmed_signal.symbol
                ))
                if self.l1_snapshot_fetcher is not None else None
            )
            current_price = await quote_task
            quote_latency_ms = (perf_counter() - quote_started) * 1000.0
            assessment = self.htf_market_delivery_policy.assess(
                base_signal_id=trade_signal_id(base_signal),
                signal=confirmed_signal,
                current_price=current_price,
                evaluated_at=datetime.now(timezone.utc),
                quote_latency_ms=quote_latency_ms,
            )
            depth_task = (
                asyncio.create_task(asyncio.to_thread(
                    self.depth_snapshot_fetcher, confirmed_signal.symbol
                ))
                if self.depth_snapshot_fetcher is not None else None
            )
            l1_snapshot = None
            if l1_task is not None:
                try:
                    l1_snapshot = await l1_task
                except Exception as exc:
                    self.diagnostics["htf_l1_failures"] += 1
                    logger.warning(
                        "HTF L1 telemetry failed without affecting %s: %s",
                        confirmed_signal.symbol, exc,
                    )
            depth_snapshot = None
            depth_estimates = ()
            if depth_task is not None:
                try:
                    depth_snapshot = await depth_task
                    depth_estimates = tuple(
                        depth_snapshot.estimate(side, notional)
                        for notional in self.depth_reference_notionals
                        for side in (SignalSide.BUY, SignalSide.SELL)
                    )
                except Exception as exc:
                    self.diagnostics["htf_depth_failures"] += 1
                    logger.warning(
                        "HTF depth telemetry failed without affecting %s: %s",
                        confirmed_signal.symbol, exc,
                    )
            self.htf_quote_assessments[assessment.confirmation_signal_id] = assessment
            counter = {
                "ACTIONABLE": "htf_quote_actionable",
                "MISSED": "htf_quote_missed",
                "INVALIDATED": "htf_quote_invalidated",
                "EXPIRED": "htf_quote_expired",
            }[assessment.stage.value]
            self.diagnostics[counter] += 1
            plan = None
            paper_events = ()
            portfolio_decision = None
            scheduling_decisions = ()
            if assessment.stage is OpportunityStage.ACTIONABLE:
                plan = HTFShadowTradePlan(
                    trade_id=(
                        f"{assessment.confirmation_signal_id}:"
                        f"{assessment.policy_version}"
                    ),
                    base_signal_id=assessment.base_signal_id,
                    confirmation_signal_id=assessment.confirmation_signal_id,
                    symbol=confirmed_signal.symbol,
                    side=confirmed_signal.side,
                    entry_price=assessment.current_price,
                    stop_loss=confirmed_signal.stop_loss,
                    take_profit=confirmed_signal.take_profit,
                    opened_at=assessment.evaluated_at,
                    commission_rate=self.htf_shadow_commission_rate,
                    policy_version="exp0022-prospective-outcome-v1",
                )
                if self.scheduling_enabled:
                    try:
                        scheduling_decisions = tuple(
                            self.scheduling_policy.evaluate(
                                plan, estimate, decision_at=depth_snapshot.captured_at
                            )
                            for estimate in depth_estimates
                            if estimate.side is plan.side
                        )
                        scheduling_counters = {
                            "DIRECT_MARKET": "scheduling_direct_market",
                            "TWAP_CANDIDATE": "scheduling_twap_candidate",
                            "VETO_INSUFFICIENT_DEPTH": "scheduling_depth_veto",
                        }
                        for decision in scheduling_decisions:
                            self.diagnostics[
                                scheduling_counters[decision.verdict.value]
                            ] += 1
                    except Exception as exc:
                        self.diagnostics["scheduling_failures"] += 1
                        logger.warning(
                            "Large-order scheduling assessment failed for %s: %s",
                            confirmed_signal.symbol, exc,
                        )
            assessment_inserted = True
            plan_inserted = plan is not None
            async with self._portfolio_decision_lock:
                if plan is not None:
                    try:
                        exposures = (
                            await asyncio.to_thread(
                                self.journal.open_portfolio_exposures
                            )
                            if self.journal else ()
                        )
                        portfolio_decision = self.portfolio_risk_policy.evaluate(
                            plan, exposures, decision_at=assessment.evaluated_at
                        )
                        counter = (
                            "portfolio_risk_approved"
                            if portfolio_decision.verdict is PortfolioRiskVerdict.APPROVE
                            else "portfolio_risk_vetoed"
                        )
                        self.diagnostics[counter] += 1
                        if (
                            self.paper_execution_enabled
                            and portfolio_decision.verdict is PortfolioRiskVerdict.APPROVE
                        ):
                            terminal_at = (
                                depth_snapshot.captured_at
                                if depth_snapshot is not None
                                else datetime.now(timezone.utc)
                            )
                            paper_events = tuple(
                                event
                                for notional in self.depth_reference_notionals
                                for event in self.paper_execution.simulate(
                                    plan, notional,
                                    created_at=assessment.evaluated_at,
                                    terminal_at=terminal_at,
                                    depth=depth_snapshot,
                                )
                            )
                    except Exception as exc:
                        self.diagnostics["portfolio_risk_failures"] += 1
                        logger.warning(
                            "Portfolio shadow decision failed closed for %s: %s",
                            confirmed_signal.symbol, exc,
                        )
                if self.journal:
                    assessment_inserted, plan_inserted = await asyncio.to_thread(
                        self.journal.save_htf_shadow_delivery_bundle,
                        confirmed_signal.symbol,
                        assessment,
                        plan,
                        l1_snapshot,
                        depth_snapshot,
                        depth_estimates,
                        paper_events,
                        portfolio_decision,
                        scheduling_decisions,
                    )
            if l1_snapshot is not None:
                self.diagnostics["htf_l1_snapshots"] += 1
            if depth_snapshot is not None:
                self.diagnostics["htf_depth_snapshots"] += 1
            self.diagnostics["paper_order_events"] += len(paper_events)
            if plan is not None:
                self.htf_shadow_positions[plan.trade_id] = (plan, 0.0, 0.0)
                if plan_inserted:
                    self.diagnostics["htf_shadow_trades_opened"] += 1
            self.scan_logs.append({
                "symbol": confirmed_signal.symbol,
                "available_at": assessment.evaluated_at.isoformat(),
                "level": "INFO",
                "message": (
                    "HTF confirmation quote assessed; stage=HTF_MARKET_DELIVERY "
                    f"lifecycle={assessment.stage.value} "
                    f"reason={assessment.reason_code.value} "
                    f"drift_r={assessment.adverse_entry_drift_r:.4f} "
                    f"live_rr={assessment.live_rr:.4f} "
                    f"age_ms={assessment.confirmation_age_ms:.1f} "
                    f"quote_latency_ms={assessment.quote_latency_ms:.1f}"
                    + (
                        f" spread_bps={l1_snapshot.spread_bps:.4f} "
                        f"funding={l1_snapshot.funding_rate:.8f}"
                        if l1_snapshot is not None else " l1=UNAVAILABLE"
                    )
                    + (
                        f" depth_levels={depth_snapshot.requested_limit}"
                        if depth_snapshot is not None else " depth=UNAVAILABLE"
                    )
                    + (
                        f" portfolio={portfolio_decision.verdict.value}"
                        f" portfolio_reason={portfolio_decision.reason_code.value}"
                        if portfolio_decision is not None
                        else " portfolio=UNAVAILABLE"
                    )
                    + f" scheduling_decisions={len(scheduling_decisions)}"
                ),
            })
        except Exception as exc:
            self.diagnostics["htf_quote_failures"] += 1
            self.scan_logs.append({
                "symbol": confirmed_signal.symbol,
                "available_at": datetime.now(timezone.utc).isoformat(),
                "level": "WARNING",
                "message": (
                    "HTF confirmation quote unavailable; "
                    f"stage=HTF_MARKET_DELIVERY reason=QUOTE_ERROR "
                    f"error={type(exc).__name__}"
                ),
            })
            logger.warning(
                "HTF confirmation quote failed without affecting %s: %s",
                confirmed_signal.symbol,
                exc,
            )

    def _schedule_htf_confirmation_quote(self, base_signal, confirmed_signal) -> None:
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        task = loop.create_task(
            self._capture_htf_confirmation_quote(base_signal, confirmed_signal)
        )
        self._htf_quote_tasks.add(task)
        task.add_done_callback(self._htf_quote_tasks.discard)

    def _restore_htf_shadow_positions(self) -> None:
        if self._htf_shadow_positions_restored:
            return
        self._htf_shadow_positions_restored = True
        if not self.journal:
            return
        for row in self.journal.open_htf_shadow_trade_states():
            plan = HTFShadowTradePlan(
                trade_id=row["id"],
                base_signal_id=row["base_signal_id"],
                confirmation_signal_id=row["confirmation_signal_id"],
                symbol=row["symbol"],
                side=SignalSide(row["side"]),
                entry_price=float(row["entry_price"]),
                stop_loss=float(row["stop_loss"]),
                take_profit=float(row["take_profit"]),
                opened_at=datetime.fromisoformat(row["opened_at"]),
                commission_rate=float(row["commission_rate"]),
                policy_version=row["policy_version"],
            )
            self.htf_shadow_positions[plan.trade_id] = (
                plan,
                float(row["current_mfe_r"]),
                float(row["current_mae_r"]),
            )

    def _advance_htf_shadow_positions(self, candle: Candlestick) -> None:
        self._restore_htf_shadow_positions()
        for trade_id, (plan, prior_mfe, prior_mae) in list(
            self.htf_shadow_positions.items()
        ):
            if plan.symbol != candle.symbol or candle.available_at <= plan.opened_at:
                continue
            try:
                observation = self.htf_shadow_trade_observer.observe(
                    plan,
                    candle,
                    prior_mfe_r=prior_mfe,
                    prior_mae_r=prior_mae,
                )
                if self.journal:
                    self.journal.save_htf_shadow_trade_observation(observation)
                if observation.outcome is ShadowTradeOutcome.OPEN:
                    self.htf_shadow_positions[trade_id] = (
                        plan,
                        observation.mfe_r,
                        observation.mae_r,
                    )
                    continue
                self.htf_shadow_positions.pop(trade_id, None)
                self._record_htf_cost_stress(plan, observation)
                self.diagnostics["htf_shadow_trades_closed"] += 1
                if observation.outcome is ShadowTradeOutcome.SAME_BAR_STOP_TARGET_AMBIGUITY:
                    self.diagnostics["htf_shadow_trade_ambiguities"] += 1
                self.scan_logs.append({
                    "symbol": plan.symbol,
                    "available_at": observation.observed_at.isoformat(),
                    "level": "INFO",
                    "message": (
                        "HTF shadow trade closed; stage=PROSPECTIVE_OUTCOME "
                        f"outcome={observation.outcome.value} "
                        f"net_r={observation.net_r:.4f} "
                        f"mfe_r={observation.mfe_r:.4f} "
                        f"mae_r={observation.mae_r:.4f}"
                    ),
                })
            except Exception as exc:
                self.diagnostics["htf_shadow_trade_failures"] += 1
                logger.warning(
                    "HTF shadow trade observation failed without affecting %s: %s",
                    plan.symbol,
                    exc,
                )

    def _record_htf_cost_stress(self, plan, observation) -> None:
        if not self.journal:
            return
        try:
            rows = self.journal.htf_cost_stress_context_rows(plan.trade_id)
            if not rows:
                self.diagnostics["htf_cost_stress_failures"] += 1
                return
            for row in rows:
                context = CostStressContext(
                    reference_notional=float(row["requested_quote_notional"]),
                    spread_bps=float(row["spread_bps"]),
                    entry_slippage_bps=float(row["entry_slippage_bps"]),
                    exit_slippage_bps=float(row["exit_slippage_bps"]),
                    visible_fill_fraction=float(row["visible_fill_fraction"]),
                    funding_rate=float(row["funding_rate"]),
                    next_funding_at=datetime.fromisoformat(row["next_funding_at"]),
                )
                for multiplier in self.htf_cost_stress_multipliers:
                    result = self.htf_cost_stress_engine.project(
                        plan, observation, context, multiplier
                    )
                    _result_id, inserted = self.journal.save_htf_cost_stress_result(
                        result
                    )
                    if inserted:
                        self.diagnostics["htf_cost_stress_rows"] += 1
        except Exception as exc:
            self.diagnostics["htf_cost_stress_failures"] += 1
            logger.warning(
                "HTF cost stress failed without affecting %s: %s", plan.symbol, exc
            )

    def _reconcile_htf_cost_stress(self) -> None:
        if not self.journal:
            return
        for row in self.journal.closed_htf_shadow_trade_states():
            plan = HTFShadowTradePlan(
                trade_id=row["id"], base_signal_id=row["base_signal_id"],
                confirmation_signal_id=row["confirmation_signal_id"],
                symbol=row["symbol"], side=SignalSide(row["side"]),
                entry_price=float(row["entry_price"]),
                stop_loss=float(row["stop_loss"]),
                take_profit=float(row["take_profit"]),
                opened_at=datetime.fromisoformat(row["opened_at"]),
                commission_rate=float(row["commission_rate"]),
                policy_version=row["policy_version"],
            )
            observation = HTFShadowTradeObservation(
                trade_id=plan.trade_id,
                observed_at=datetime.fromisoformat(row["terminal_observed_at"]),
                outcome=ShadowTradeOutcome(row["terminal_outcome"]),
                mfe_r=float(row["terminal_mfe_r"]),
                mae_r=float(row["terminal_mae_r"]),
                gross_r=float(row["terminal_gross_r"]),
                fees_r=float(row["terminal_fees_r"]),
                net_r=float(row["terminal_net_r"]),
            )
            self._record_htf_cost_stress(plan, observation)

    def _record_htf_strategy_evaluation(
        self,
        candle: Candlestick,
        *,
        recovery_mode: bool,
        status: StrategyEvaluationStatus,
        reason_code: str,
        active_candidate_count: int,
        new_entry_gap_count: int,
        generated_signal_count: int,
        error_type: str | None = None,
    ) -> bool:
        """Persist liveness telemetry without affecting the strategy path."""
        if not self.strategy_evaluation_enabled or self.journal is None:
            return False
        try:
            observation = StrategyEvaluationObservation(
                cohort_id=self.strategy_evaluation_cohort_id,
                symbol=candle.symbol,
                timeframe=candle.timeframe,
                event_time=candle.event_time,
                available_at=candle.available_at,
                observed_at=max(datetime.now(timezone.utc), candle.available_at),
                quality=(
                    StrategyEvaluationQuality.RECOVERED
                    if recovery_mode else StrategyEvaluationQuality.LIVE
                ),
                status=status,
                reason_code=reason_code,
                active_candidate_count=active_candidate_count,
                new_entry_gap_count=new_entry_gap_count,
                generated_signal_count=generated_signal_count,
                error_type=error_type,
                strategy_policy_version=self.htf_shadow_strategy.policy_version,
                policy_version=self.strategy_evaluation_policy_version,
            )
            _observation_id, inserted = self.journal.save_htf_strategy_evaluation(
                observation
            )
            if inserted:
                self.diagnostics["strategy_evaluation_observations"] += 1
            return True
        except Exception as exc:
            self.diagnostics["strategy_evaluation_failures"] += 1
            logger.warning(
                "Strategy liveness observation failed without affecting %s: %s",
                candle.symbol,
                exc,
            )
            return False

    def _update_htf_prospective_shadow(
        self, candle: Candlestick, *, recovery_mode: bool = False
    ) -> None:
        """Advance the frozen HTF model without notification or trade authority."""
        evaluation_recorded = False
        active_candidate_count = 0
        new_entry_gap_count = 0
        try:
            if candle.symbol not in self.htf_shadow_symbols:
                return
            source = list(self.candles_by_symbol.get(candle.symbol, ()))
            self._merge_htf_shadow_source(candle.symbol, source)
            hourly = [
                item
                for item in self.htf_shadow_hourly_by_symbol.get(candle.symbol, [])
                if item.available_at <= candle.available_at
            ]
            if not hourly or hourly[-1].available_at != candle.available_at:
                evaluation_recorded = self._record_htf_strategy_evaluation(
                    candle,
                    recovery_mode=recovery_mode,
                    status=StrategyEvaluationStatus.SOURCE_NOT_READY,
                    reason_code="LATEST_HOURLY_SOURCE_MISMATCH",
                    active_candidate_count=0,
                    new_entry_gap_count=0,
                    generated_signal_count=0,
                )
                return
            self._advance_htf_shadow_positions(hourly[-1])
            active_ids = (
                self.journal.active_htf_shadow_base_ids(symbol=candle.symbol)
                if self.journal else set()
            )
            active_candidate_count = len(active_ids)
            evaluated_at = hourly[-1].available_at
            needs_restore = bool(active_ids.difference(self._htf_shadow_seen))
            latest_gaps = self.fvg_detector.detect_fvgs(
                hourly[-3:], as_of=evaluated_at
            )
            has_new_entry_gap = any(
                gap.created_at == evaluated_at for gap in latest_gaps
            )
            new_entry_gap_count = sum(
                gap.created_at == evaluated_at for gap in latest_gaps
            )
            signals = ()
            supports_fast_path = bool(getattr(
                self.htf_shadow_strategy,
                "supports_latest_entry_fast_path",
                False,
            ))
            if needs_restore or has_new_entry_gap or not supports_fast_path:
                daily = self.aggregator.aggregate_candles(hourly, "1d")
                four_hour = self.aggregator.aggregate_candles(hourly, "4h")
                if daily and four_hour:
                    keyword = (
                        {"new_entry_at": evaluated_at}
                        if supports_fast_path and not needs_restore else {}
                    )
                    signals = self.htf_shadow_strategy.generate_signals(
                        daily, four_hour, hourly, **keyword
                    )
                    self.htf_shadow_provenance.update({
                        item.signal_id: item
                        for item in getattr(
                            self.htf_shadow_strategy,
                            "last_signal_provenance",
                            (),
                        )
                    })
                    evaluation_recorded = self._record_htf_strategy_evaluation(
                        candle,
                        recovery_mode=recovery_mode,
                        status=StrategyEvaluationStatus.EVALUATED,
                        reason_code=(
                            "ACTIVE_CANDIDATE_RESTORE"
                            if needs_restore else "LATEST_FVG_FULL_SCAN"
                            if has_new_entry_gap else "FULL_SCAN_REQUIRED"
                        ),
                        active_candidate_count=active_candidate_count,
                        new_entry_gap_count=new_entry_gap_count,
                        generated_signal_count=len(signals),
                    )
                else:
                    evaluation_recorded = self._record_htf_strategy_evaluation(
                        candle,
                        recovery_mode=recovery_mode,
                        status=StrategyEvaluationStatus.SOURCE_NOT_READY,
                        reason_code="DAILY_OR_4H_SOURCE_NOT_READY",
                        active_candidate_count=active_candidate_count,
                        new_entry_gap_count=new_entry_gap_count,
                        generated_signal_count=0,
                    )
            else:
                evaluation_recorded = self._record_htf_strategy_evaluation(
                    candle,
                    recovery_mode=recovery_mode,
                    status=StrategyEvaluationStatus.PREFILTER_NO_NEW_FVG,
                    reason_code="LATEST_FVG_PREFILTER_CLEAR",
                    active_candidate_count=active_candidate_count,
                    new_entry_gap_count=0,
                    generated_signal_count=0,
                )
            for signal in signals:
                signal_id = trade_signal_id(signal)
                if signal_id in self._htf_shadow_seen:
                    continue
                is_new = signal.created_at == evaluated_at
                is_restorable = signal_id in active_ids
                if not is_new and not is_restorable:
                    continue
                self._htf_shadow_seen.add(signal_id)
                if is_restorable:
                    self.htf_shadow_armed[signal_id] = signal
                    continue
                economics = self.htf_shadow_economics.evaluate(signal)
                if not economics.approved:
                    self._save_htf_shadow_event(
                        signal,
                        event_type="BASE_COST_REJECTED",
                        reason_code=economics.reason_code,
                        decision_time=evaluated_at,
                        recovery_mode=recovery_mode,
                    )
                    self.diagnostics["htf_shadow_terminal"] += 1
                    continue
                self.htf_shadow_armed[signal_id] = signal
                self._save_htf_shadow_event(
                    signal,
                    event_type="ARMED",
                    reason_code="STRONG_RECLAIM_COST_APPROVED",
                    decision_time=evaluated_at,
                    recovery_mode=recovery_mode,
                )
                self.diagnostics["htf_shadow_armed"] += 1

            pending = {
                EntryConfirmationStatus.PENDING_UNTOUCHED,
                EntryConfirmationStatus.PENDING_AFTER_TOUCH,
            }
            for signal_id, signal in list(self.htf_shadow_armed.items()):
                result = self.htf_shadow_confirmer.confirm(
                    signal,
                    hourly,
                    evaluated_at=evaluated_at,
                )
                if result.status in pending:
                    continue
                event_type = result.status.value
                reason_code = result.status.value
                confirmed = result.confirmed_signal
                if result.status is EntryConfirmationStatus.CONFIRMED:
                    economics = self.htf_shadow_economics.evaluate(confirmed)
                    if not economics.approved:
                        event_type = "CONFIRMATION_COST_REJECTED"
                        reason_code = economics.reason_code
                        confirmed = None
                    else:
                        self.diagnostics["htf_shadow_confirmed"] += 1
                self._save_htf_shadow_event(
                    signal,
                    event_type=event_type,
                    reason_code=reason_code,
                    decision_time=result.decision_time,
                    confirmed_signal=confirmed,
                    recovery_mode=recovery_mode,
                )
                if confirmed is not None:
                    self._record_strategy_metadata(
                        signal,
                        confirmed,
                        hourly,
                        recovery_mode=recovery_mode,
                    )
                if confirmed is not None and not recovery_mode:
                    self._schedule_htf_confirmation_quote(signal, confirmed)
                self.htf_shadow_armed.pop(signal_id, None)
                self.diagnostics["htf_shadow_terminal"] += 1
        except Exception as exc:
            if not evaluation_recorded:
                self._record_htf_strategy_evaluation(
                    candle,
                    recovery_mode=recovery_mode,
                    status=StrategyEvaluationStatus.PIPELINE_ERROR,
                    reason_code="HTF_STRATEGY_PIPELINE_ERROR",
                    active_candidate_count=active_candidate_count,
                    new_entry_gap_count=new_entry_gap_count,
                    generated_signal_count=0,
                    error_type=type(exc).__name__,
                )
            self.diagnostics["htf_shadow_failures"] = int(
                self.diagnostics.get("htf_shadow_failures", 0)
            ) + 1
            self.scan_logs.append({
                "symbol": candle.symbol,
                "available_at": candle.available_at.isoformat(),
                "level": "WARNING",
                "message": (
                    "HTF prospective shadow unavailable; stage=HTF_SHADOW "
                    f"reason=PIPELINE_ERROR error={type(exc).__name__}"
                ),
            })
            logger.warning(
                "HTF prospective shadow failed without affecting %s: %s",
                candle.symbol,
                exc,
            )

    async def _deliver_notification(self, signal, signal_id: str) -> bool:
        delivery_started = perf_counter()
        dispatch_started_at = datetime.now(timezone.utc)
        # At-most-once delivery: after a POST leaves this process, a timeout
        # cannot tell us whether Telegram accepted it. Retrying that ambiguous
        # request creates duplicate messages, so uncertain results are surfaced
        # for audit/manual action and are never re-dispatched automatically.
        notification_task = asyncio.create_task(
            asyncio.to_thread(self.notifier.send_signal, signal)
        )
        shadow_task = asyncio.create_task(
            self._capture_shadow_delivery_assessment(
                signal, signal_id, dispatch_started_at
            )
        )
        sent = await notification_task
        await shadow_task
        error = getattr(self.notifier, "last_error", None)
        outcome = "SENT" if sent else getattr(self.notifier, "last_outcome", "FAILED")
        if outcome not in {"SENT", "FAILED", "UNCERTAIN"}:
            outcome = "FAILED"
        delivery_latency_ms = (perf_counter() - delivery_started) * 1000.0
        self.notification_statuses[self._signal_key(signal)] = {
            "notification_status": outcome,
            "notification_error": None if sent else error,
            "delivery_latency_ms": round(delivery_latency_ms, 1),
        }
        self.diagnostics["last_delivery_latency_ms"] = round(delivery_latency_ms, 1)
        if self.journal:
            try:
                await asyncio.to_thread(
                    self.journal.mark_notification,
                    signal_id,
                    status=outcome,
                    error=error,
                    notified_at=datetime.now(timezone.utc) if sent else None,
                )
            except Exception as exc:
                logger.exception("Could not persist Telegram delivery state: %s", exc)
        key = {
            "SENT": "telegram_sent",
            "FAILED": "telegram_failed",
            "UNCERTAIN": "telegram_uncertain",
        }[outcome]
        self.diagnostics[key] = int(self.diagnostics.get(key, 0)) + 1
        if sent:
            message = f"Telegram notification delivered for {signal.symbol}"
        elif outcome == "UNCERTAIN":
            message = (
                f"Telegram delivery uncertain for {signal.symbol}; "
                f"stage=DISPATCH reason=AMBIGUOUS_RESPONSE_NO_RETRY error={error}"
            )
        else:
            message = f"Telegram notification failed for {signal.symbol}: {error}"
        self.scan_logs.append(
            {
                "symbol": signal.symbol,
                "available_at": datetime.now(timezone.utc).isoformat(),
                "level": "INFO" if sent else "WARNING" if outcome == "UNCERTAIN" else "ERROR",
                "message": message,
            }
        )
        self.scan_logs[:] = self.scan_logs[-1000:]
        if sent:
            logger.info("Telegram notification delivered: %s", signal.symbol)
        elif outcome == "UNCERTAIN":
            logger.warning("%s", message)
        else:
            logger.error("%s", message)
        return sent

    def _schedule_notification(self, signal, signal_id: str) -> None:
        task = asyncio.create_task(self._deliver_notification(signal, signal_id))
        self._notification_tasks.add(task)

        def complete(done: asyncio.Task) -> None:
            self._notification_tasks.discard(done)
            if not done.cancelled() and done.exception() is not None:
                logger.error("Notification task failed: %s", done.exception())

        task.add_done_callback(complete)

    async def run(self) -> None:
        self.running = True
        try:
            if self.journal:
                issues = await asyncio.to_thread(
                    self.journal.htf_shadow_reconciliation_issues
                )
                self.diagnostics["htf_reconciliation_issues"] = len(issues)
                for issue in issues:
                    self.scan_logs.append({
                        "symbol": "SYSTEM",
                        "available_at": issue["evaluated_at"],
                        "level": "WARNING",
                        "message": (
                            "HTF shadow reconciliation gap; "
                            f"stage=RECONCILIATION reason={issue['reason_code']} "
                            f"confirmation={issue['confirmation_signal_id']}"
                        ),
                    })
                await asyncio.to_thread(self._reconcile_htf_cost_stress)
            if not self.htf_shadow_only:
                for signal, signal_id in self.startup_notifications:
                    self._schedule_notification(signal, signal_id)
            self.startup_notifications.clear()
            if not self.candles_by_symbol:
                await self.warm_up()
            self._recover_startup_closed_bars()
            async for candle in self.streamer.stream():
                candles = self.candles_by_symbol.setdefault(candle.symbol, [])
                if candles and candle.event_time <= candles[-1].event_time:
                    continue
                recovered = await self._recover_closed_bar_gap(candle)
                for recovered_candle in recovered:
                    previous = candles[-1] if candles else None
                    self._record_portfolio_return_observation(
                        recovered_candle, previous, recovery_mode=True
                    )
                    candles.append(recovered_candle)
                    candles[:] = candles[-500:]
                    self.last_scan_at = recovered_candle.available_at
                    self._update_htf_prospective_shadow(
                        recovered_candle, recovery_mode=True
                    )
                previous = candles[-1] if candles else None
                self._record_portfolio_return_observation(
                    candle, previous, recovery_mode=False
                )
                candles.append(candle)
                candles[:] = candles[-500:]
                self.last_scan_at = candle.available_at
                if self.outcome_checker and not self.htf_shadow_only:
                    self.outcome_checker.process_candle(candle)
                logger.info(
                    "Closed candle received; symbol=%s cohort_size=%d",
                    candle.symbol,
                    len(self.streamer.symbols),
                )
                self.scan_logs.append({"symbol": candle.symbol, "available_at": candle.available_at.isoformat(), "level": "INFO", "message": "Candle closed"})
                if self.htf_shadow_only:
                    self._update_htf_prospective_shadow(candle)
                    self.diagnostics["closed_candles"] = sum(
                        len(items) for items in self.candles_by_symbol.values()
                    )
                    self.diagnostics["symbols_with_data"] = sum(
                        bool(items) for items in self.candles_by_symbol.values()
                    )
                    self.scan_logs.append({
                        "symbol": candle.symbol,
                        "available_at": candle.available_at.isoformat(),
                        "level": "INFO",
                        "message": (
                            "HTF shadow-only scan complete; legacy_strategy=false "
                            "telegram=false execution=false"
                        ),
                    })
                    self.scan_logs[:] = self.scan_logs[-1000:]
                    continue
                swings, breaks, sweeps, fvgs, obs = self._update_diagnostics_for_symbol(
                    candle.symbol, candles
                )
                self._update_htf_prospective_shadow(candle)
                mss_count = sum(event.break_type.value == "MSS" for event in breaks)
                if sweeps and sweeps[-1].confirmed_at == candle.available_at:
                    latest_sweep = sweeps[-1]
                    self.recent_sweeps.append({
                        "symbol": candle.symbol,
                        "type": latest_sweep.sweep_type.value,
                        "level": latest_sweep.swept_level_price,
                        "confirmed_at": latest_sweep.confirmed_at.isoformat(),
                    })
                    self.recent_sweeps[:] = self.recent_sweeps[-200:]
                    self.scan_logs.append({
                        "symbol": candle.symbol,
                        "available_at": candle.available_at.isoformat(),
                        "level": "INFO",
                        "message": (
                            "Liquidity sweep confirmed; "
                            f"type={latest_sweep.sweep_type.value} "
                            f"level={latest_sweep.swept_level_price:.8f}"
                        ),
                    })
                strategy = self.strategy_by_symbol.setdefault(
                    candle.symbol,
                    PO3StrategyEngine(
                        min_rr=self.min_rr,
                    ),
                )
                raw_signals = strategy.generate_signals(
                    candles, sweeps, breaks, fvgs, obs, as_of=candle.available_at
                )
                current_signals = self._current_bar_signals(
                    raw_signals, candle.available_at
                )
                stale_suppressed = len(raw_signals) - len(current_signals)
                signals = self._score_with_htf(
                    current_signals, candles, candle.available_at
                )
                htf_filtered = len(current_signals) - len(signals)
                risk_approved = []
                for candidate in signals:
                    decision = self.stop_guard.evaluate(
                        candidate, self.price_steps.get(candidate.symbol)
                    )
                    if decision.approved:
                        cost_decision = self.cost_guard.evaluate(candidate)
                        if cost_decision.approved:
                            risk_approved.append(candidate)
                            continue
                        self.diagnostics["cost_rejected"] += 1
                        self.scan_logs.append({
                            "symbol": candidate.symbol,
                            "available_at": candidate.created_at.isoformat(),
                            "level": "INFO",
                            "message": (
                                "Risk veto; stage=EXECUTION_COST_FEASIBILITY "
                                f"reason={cost_decision.reason_code} "
                                f"stop_cost_r={cost_decision.estimated_stop_cost_r} "
                                f"net_reward_r={cost_decision.net_reward_r} "
                                f"policy={cost_decision.policy_version}"
                            ),
                        })
                        continue
                    self.diagnostics["stop_rejected"] += 1
                    self.scan_logs.append({
                        "symbol": candidate.symbol,
                        "available_at": candidate.created_at.isoformat(),
                        "level": "INFO",
                        "message": (
                            "Risk veto; stage=STOP_GUARD "
                            f"reason={decision.reason_code} "
                            f"stop_ticks={decision.stop_ticks} "
                            f"required_ticks={decision.required_ticks}"
                        ),
                    })
                signals = risk_approved
                self.diagnostics["raw_candidates"] = strategy.last_raw_candidates
                self.diagnostics["rr_rejected"] = strategy.last_rr_rejected
                self.diagnostics["duplicate_suppressed"] += strategy.last_duplicate_suppressed
                self.diagnostics["stale_suppressed"] = stale_suppressed
                self.diagnostics["htf_filtered"] = htf_filtered
                logger.info(
                    "Scan complete: %d symbol(s) ready, %d current signal(s), %d stale suppressed",
                    len(self.candles_by_symbol),
                    len(signals),
                    stale_suppressed,
                )
                self.scan_logs.append({"symbol": candle.symbol, "available_at": candle.available_at.isoformat(), "level": "INFO", "message": f"Scan complete; swings={len(swings)} sweeps={len(sweeps)} mss={mss_count} fvgs={len(fvgs)} current_signals={len(signals)} rr_rejected={strategy.last_rr_rejected} stop_rejected_total={self.diagnostics['stop_rejected']} stale_suppressed={stale_suppressed}"})
                self.scan_logs[:] = self.scan_logs[-1000:]
                for signal in signals:
                    key = self._signal_key(signal)
                    if key in self._notified:
                        continue
                    self._notified.add(key)
                    signal_id = ""
                    if self.journal:
                        signal_id, inserted = self.journal.save_signal_if_new(signal)
                        if not inserted:
                            self.diagnostics["duplicate_suppressed"] += 1
                            self.scan_logs.append({
                                "symbol": signal.symbol,
                                "available_at": signal.created_at.isoformat(),
                                "level": "INFO",
                                "message": "Duplicate setup suppressed; existing journal claim retained",
                            })
                            self._record_shadow_exit_plan(
                                signal,
                                signal_id,
                                candles=candles,
                                swings=swings,
                                fvgs=fvgs,
                            )
                            continue
                    self.signal_history.append(signal)
                    self.signal_history[:] = self.signal_history[-500:]
                    self._remember_signal_context(signal, sweeps, breaks, fvgs)
                    self.diagnostics["signals"] = len(self.signal_history)
                    detected_at = datetime.now(timezone.utc)
                    self.diagnostics["last_detection_latency_ms"] = round(
                        max(0.0, (detected_at - signal.created_at).total_seconds() * 1000.0),
                        1,
                    )
                    self.notification_statuses[key] = {
                        "notification_status": "PENDING",
                        "notification_error": None,
                    }
                    # Yield immediately so the network delivery task can start
                    # before non-critical logging and dashboard bookkeeping.
                    self._schedule_notification(signal, signal_id)
                    await asyncio.sleep(0)
                    self._record_shadow_exit_plan(
                        signal,
                        signal_id,
                        candles=candles,
                        swings=swings,
                        fvgs=fvgs,
                    )
                    logger.info(
                        "[SIGNAL FOUND] %s %s entry=%.8f rr=%.2f",
                        signal.symbol,
                        signal.side.value,
                        signal.entry_price,
                        signal.risk_reward_ratio,
                    )
                    self.scan_logs.append({
                        "symbol": signal.symbol,
                        "available_at": signal.created_at.isoformat(),
                        "level": "INFO",
                        "message": (
                            f"Signal confirmed; side={signal.side.value} "
                            f"entry={signal.entry_price:.8f} "
                            f"stop={signal.stop_loss:.8f} "
                            f"rr={signal.risk_reward_ratio:.2f}"
                        ),
                    })
                    self.scan_logs[:] = self.scan_logs[-1000:]
                if self.journal:
                    self.metrics = self.journal.metrics()
        finally:
            if self._htf_quote_tasks:
                await asyncio.gather(
                    *tuple(self._htf_quote_tasks), return_exceptions=True
                )
            self.running = False


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    parser = argparse.ArgumentParser(description="Run the closed-bar Binance live runner")
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--symbols", nargs="+", help="Symbols, comma-separated or space-separated (overrides --symbol)")
    parser.add_argument("--top-volume", type=int, metavar="N", help="Discover top N USDT perpetuals by 24h volume")
    parser.add_argument("--interval", default="1h", choices=["15m", "1h", "4h", "1d"])
    parser.add_argument("--min-rr", type=float, default=1.5)
    parser.add_argument("--min-stop-ticks", type=float, default=3.0)
    parser.add_argument("--assumed-commission-rate", type=float, default=0.0004)
    parser.add_argument("--assumed-slippage-pct", type=float, default=0.0)
    parser.add_argument("--max-stop-cost-r", type=float, default=1.0)
    parser.add_argument("--min-net-reward-r", type=float, default=1.0)
    parser.add_argument("--risk-pct", type=float, default=0.005)
    parser.add_argument("--htf-interval", choices=["1h", "4h", "1d"], default="1h")
    parser.add_argument("--require-htf-alignment", action="store_true")
    parser.add_argument("--delivery-shadow-max-entry-distance-r", type=float, default=0.25)
    parser.add_argument("--delivery-shadow-validity-hours", type=float, default=24.0)
    parser.add_argument(
        "--htf-shadow-config",
        default="configs/execution/exp0022_delivery_shadow_v1.json",
    )
    parser.add_argument(
        "--htf-shadow-only",
        action="store_true",
        help="Run only the frozen HTF research collector; disable legacy signals and Telegram",
    )
    parser.add_argument(
        "--request-telemetry-path",
        help="Observation-only atomic public REST telemetry path",
    )
    parser.add_argument(
        "--request-resilience-config",
        help="Validated public GET budget/retry/circuit policy",
    )
    args = parser.parse_args()
    request_resilience = configure_public_request_telemetry(
        Path(args.request_telemetry_path) if args.request_telemetry_path else None,
        (
            Path(args.request_resilience_config)
            if args.request_resilience_config
            else None
        ),
    )
    if args.top_volume is not None:
        if args.top_volume < 0:
            parser.error("--top-volume must be non-negative")
        symbols = BinanceKlineStreamer.top_volume_symbols(args.top_volume)
    elif args.symbols:
        symbols = [
            symbol.strip().upper()
            for value in args.symbols
            for symbol in value.split(",")
            if symbol.strip()
        ]
    else:
        symbols = [args.symbol]
    config_path = Path(args.htf_shadow_config)
    shadow_config = json.loads(config_path.read_text(encoding="utf-8"))
    if shadow_config.get("policy_version") != "exp0022-delivery-shadow-v1":
        parser.error("--htf-shadow-config has an unsupported policy_version")
    htf_shadow_config = shadow_config.get("htf_model")
    if not isinstance(htf_shadow_config, dict):
        parser.error("--htf-shadow-config must contain an htf_model object")
    configured_symbols = tuple(
        str(symbol).strip().upper()
        for symbol in htf_shadow_config.get("universe_symbols", ())
    )
    if args.htf_shadow_only and tuple(symbols) != configured_symbols:
        parser.error(
            "HTF_SHADOW_ONLY runtime symbols must exactly match the preregistered "
            "config universe and order"
        )
    market_delivery_config = shadow_config.get("market_delivery")
    if not isinstance(market_delivery_config, dict):
        parser.error("--htf-shadow-config must contain a market_delivery object")
    l1_config = shadow_config.get("l1_telemetry", {})
    if not isinstance(l1_config, dict):
        parser.error("--htf-shadow-config l1_telemetry must be an object")
    if l1_config.get("enabled", False) and l1_config.get("schema_version") != 1:
        parser.error("unsupported L1 telemetry schema_version")
    depth_config = shadow_config.get("depth_telemetry", {})
    if not isinstance(depth_config, dict):
        parser.error("--htf-shadow-config depth_telemetry must be an object")
    depth_limit = int(depth_config.get("limit", 20))
    if depth_config.get("enabled", False) and depth_limit not in {5, 10, 20}:
        parser.error("depth telemetry limit must be 5, 10, or 20")
    depth_notionals = tuple(
        float(value) for value in depth_config.get("reference_notionals_usdt", ())
    )
    if depth_config.get("enabled", False) and (
        not depth_notionals or any(value <= 0 for value in depth_notionals)
    ):
        parser.error("depth reference notionals must be positive")
    cost_stress_config = shadow_config.get("cost_stress", {})
    if not isinstance(cost_stress_config, dict):
        parser.error("--htf-shadow-config cost_stress must be an object")
    cost_stress_multipliers = tuple(
        int(value) for value in cost_stress_config.get("multipliers", (1, 2, 3))
    )
    if cost_stress_config.get("enabled", False) and cost_stress_multipliers != (1, 2, 3):
        parser.error("cost stress multipliers must be [1, 2, 3]")
    funding_interval_hours = float(
        cost_stress_config.get("funding_interval_hours", 8.0)
    )
    if funding_interval_hours <= 0:
        parser.error("cost stress funding interval must be positive")
    paper_config = shadow_config.get("paper_execution", {})
    if not isinstance(paper_config, dict):
        parser.error("--htf-shadow-config paper_execution must be an object")
    portfolio_config_path = Path(shadow_config.get(
        "portfolio_risk_config", "configs/risk/portfolio_inventory_shadow_v1.json"
    ))
    portfolio_config = json.loads(portfolio_config_path.read_text(encoding="utf-8"))
    if portfolio_config.get("policy_version") != "portfolio-inventory-shadow-v1":
        parser.error("unsupported portfolio risk policy_version")
    missing_portfolio_symbols = set(symbols) - set(portfolio_config.get("symbol_clusters", {}))
    if missing_portfolio_symbols:
        parser.error("portfolio risk config does not map every runtime symbol")
    dependence_config = shadow_config.get(
        "portfolio_dependence_observation", {"enabled": False}
    )
    if not isinstance(dependence_config, dict):
        parser.error("portfolio_dependence_observation must be an object")
    dependence_config = dict(dependence_config)
    dependence_config["cohort_id"] = shadow_config.get("cohort_id", "UNREGISTERED")
    scheduling_config = shadow_config.get("large_order_scheduling", {})
    if not isinstance(scheduling_config, dict):
        parser.error("--htf-shadow-config large_order_scheduling must be an object")
    strategy_metadata_config = shadow_config.get(
        "strategy_metadata_observation", {"enabled": False}
    )
    if not isinstance(strategy_metadata_config, dict):
        parser.error("strategy_metadata_observation must be an object")
    strategy_evaluation_config = shadow_config.get(
        "strategy_evaluation_observation", {"enabled": False}
    )
    if not isinstance(strategy_evaluation_config, dict):
        parser.error("strategy_evaluation_observation must be an object")
    strategy_evaluation_config = dict(strategy_evaluation_config)
    strategy_evaluation_config["cohort_id"] = shadow_config.get(
        "cohort_id", "UNREGISTERED"
    )
    instance_lock = SingleInstanceLock("data/live_runner.lock")
    try:
        instance_lock.acquire()
    except RuntimeError as exc:
        parser.error(str(exc))
    journal = SQLiteTradeJournal()
    if args.htf_shadow_only:
        price_steps = {}
    else:
        try:
            price_steps = fetch_price_steps(symbols)
        except Exception as exc:
            logger.warning("Price precision discovery failed; using display fallback: %s", exc)
            price_steps = {}
    runner = LiveRunner(
        BinanceKlineStreamer(symbols[0], args.interval, symbols=symbols),
        TelegramNotifier(price_steps=price_steps),
        min_rr=args.min_rr,
        min_stop_ticks=args.min_stop_ticks,
        assumed_commission_rate=args.assumed_commission_rate,
        assumed_slippage_pct=args.assumed_slippage_pct,
        max_stop_cost_r=args.max_stop_cost_r,
        min_net_reward_r=args.min_net_reward_r,
        price_steps=price_steps,
        risk_pct=args.risk_pct,
        htf_interval=args.htf_interval,
        require_htf_alignment=args.require_htf_alignment,
        journal=journal,
        delivery_shadow_max_entry_distance_r=args.delivery_shadow_max_entry_distance_r,
        delivery_shadow_validity_hours=args.delivery_shadow_validity_hours,
        htf_shadow_config=htf_shadow_config,
        market_delivery_config=market_delivery_config,
        l1_snapshot_fetcher=(
            fetch_l1_execution_snapshot if l1_config.get("enabled", False) else None
        ),
        depth_snapshot_fetcher=(
            partial(fetch_depth_execution_snapshot, limit=depth_limit)
            if depth_config.get("enabled", False) else None
        ),
        depth_reference_notionals=depth_notionals,
        cost_stress_multipliers=cost_stress_multipliers,
        cost_stress_funding_interval_hours=funding_interval_hours,
        cost_stress_policy_version=cost_stress_config.get(
            "policy_version", "exp0022-cost-stress-v1"
        ),
        paper_execution_policy_version=paper_config.get(
            "policy_version", "exp0022-paper-market-ioc-v1"
        ),
        paper_execution_enabled=paper_config.get("enabled", False),
        portfolio_risk_config=portfolio_config,
        portfolio_dependence_config=dependence_config,
        scheduling_config=scheduling_config,
        strategy_metadata_config=strategy_metadata_config,
        strategy_evaluation_config=strategy_evaluation_config,
        htf_shadow_only=args.htf_shadow_only,
        recovery_queue_max_pending=(
            request_resilience.recovery_max_pending_symbols
            if request_resilience is not None and args.htf_shadow_only
            else None
        ),
    )
    history_manifest = Path(shadow_config["htf_history_manifest"])
    try:
        runner.seed_htf_shadow_history(Path.cwd(), history_manifest)
    except Exception as exc:
        if args.htf_shadow_only:
            journal.close()
            instance_lock.release()
            parser.error(f"HTF shadow history seed is required: {exc}")
        logger.warning(
            "HTF shadow history seed failed without affecting live decisions: %s",
            exc,
        )
    try:
        try:
            asyncio.run(runner.run())
        except KeyboardInterrupt:
            print("Shutting down live streamer cleanly...")
            logger.info("Live runner stopped")
    finally:
        journal.close()
        instance_lock.release()


if __name__ == "__main__":
    main()
