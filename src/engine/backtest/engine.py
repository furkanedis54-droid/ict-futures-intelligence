"""One-candle-at-a-time deterministic backtest orchestration."""

from decimal import Decimal
from typing import List, Optional, Sequence

from core.domain import (
    AlphaQualityPolicy,
    AlphaQualityRejection,
    BacktestResult,
    Candlestick,
    EntryPolicy,
    ExitPolicy,
    FairValueGap,
    LiquiditySweep,
    Order,
    PendingOrderExpiry,
    PendingOrderInvalidation,
    PendingOrderLifecyclePolicy,
    StructuralFreshnessPolicy,
    OrderStatus,
    OrderType,
    OrderBlock,
    StructureBreak,
    SwingPoint,
    SwingType,
    TradeSignal,
)
from data.validation import DataValidator
from engine.strategy import (
    LiquidityTargetSelector,
    MultiTimeframeConfluenceEngine,
    PO3StrategyEngine,
)
from engine.imbalance import FVGDetector, OrderBlockDetector
from engine.liquidity import (
    LiquidityLifecycleManager,
    LiquidityPoolDetector,
    LiquiditySweepDetector,
)
from engine.structure import StructureBreakDetector, SwingDetector
from risk import (
    ExecutionCostFeasibilityGuard,
    ExecutionCostRejection,
    StructuralStopGuard,
)

from .execution import ExecutionEngine
from .metrics import compute_metrics
from .portfolio import PortfolioTracker
from .partial_exits import PartialExitBacktester


class DeterministicBacktestEngine:
    """Replay closed candles and share strategy/execution/portfolio semantics."""

    def __init__(
        self,
        *,
        sweeps: Sequence[LiquiditySweep] = (),
        breaks: Sequence[StructureBreak] = (),
        fvgs: Sequence[FairValueGap] = (),
        obs: Sequence[OrderBlock] = (),
        htf_swings: Sequence[SwingPoint] = (),
        initial_balance: float = 10000.0,
        risk_per_trade_pct: float = 0.01,
        execution_engine: Optional[ExecutionEngine] = None,
        strategy_engine: Optional[PO3StrategyEngine] = None,
        confluence_engine: Optional[MultiTimeframeConfluenceEngine] = None,
        require_htf_alignment: bool = True,
        require_htf_key_zone_alignment: bool = False,
        swing_left: int = 2,
        swing_right: int = 2,
        liquidity_lookback: int = 50,
        po3_lookback: int = 20,
        min_rr: float = 1.5,
        min_stop_ticks: float = 3.0,
        enable_cost_feasibility_guard: bool = True,
        max_stop_cost_r: Decimal | float | str = "1.0",
        min_net_reward_r: Decimal | float | str = "1.0",
        price_step: Decimal | float | str | None = None,
        pending_order_max_age_bars: int | None = None,
        pending_order_policy_version: str = "pending-order-unlimited-v1",
        invalidate_pending_on_opposing_mss: bool = False,
        supersede_pending_on_newer_same_side_signal: bool = False,
        structural_freshness_policy_version: str = "structural-freshness-disabled-v1",
        entry_policy: EntryPolicy = EntryPolicy.PROXIMAL_EDGE,
        alpha_quality_policy: AlphaQualityPolicy | None = None,
        exit_policies: Sequence[ExitPolicy] = (
            ExitPolicy.BASELINE,
            ExitPolicy.VARIANT_A,
            ExitPolicy.VARIANT_B,
        ),
    ) -> None:
        if not isinstance(require_htf_alignment, bool):
            raise TypeError("require_htf_alignment must be a bool")
        if not isinstance(require_htf_key_zone_alignment, bool):
            raise TypeError("require_htf_key_zone_alignment must be a bool")
        if not isinstance(enable_cost_feasibility_guard, bool):
            raise TypeError("enable_cost_feasibility_guard must be a bool")
        if pending_order_max_age_bars is not None and (
            not isinstance(pending_order_max_age_bars, int)
            or isinstance(pending_order_max_age_bars, bool)
            or pending_order_max_age_bars <= 0
        ):
            raise ValueError("pending_order_max_age_bars must be positive or None")
        if not pending_order_policy_version:
            raise ValueError("pending_order_policy_version must not be empty")
        if not isinstance(invalidate_pending_on_opposing_mss, bool):
            raise TypeError("invalidate_pending_on_opposing_mss must be a bool")
        if not isinstance(supersede_pending_on_newer_same_side_signal, bool):
            raise TypeError("supersede_pending_on_newer_same_side_signal must be a bool")
        if not isinstance(entry_policy, EntryPolicy):
            raise TypeError("entry_policy must be an EntryPolicy")
        if (
            not exit_policies
            or any(not isinstance(item, ExitPolicy) for item in exit_policies)
            or len(set(exit_policies)) != len(exit_policies)
        ):
            raise ValueError("exit_policies must contain unique ExitPolicy values")
        self._sweeps = tuple(sweeps)
        self._breaks = tuple(breaks)
        self._fvgs = tuple(fvgs)
        self._obs = tuple(obs)
        self._htf_swings = tuple(htf_swings)
        if not isinstance(liquidity_lookback, int) or isinstance(liquidity_lookback, bool) or liquidity_lookback <= 0:
            raise ValueError("liquidity_lookback must be a positive integer")
        self._swing_detector = SwingDetector(swing_left, swing_right)
        self._liquidity_lookback = liquidity_lookback
        self._break_detector = StructureBreakDetector()
        self._pool_detector = LiquidityPoolDetector()
        self._pool_lifecycle = LiquidityLifecycleManager()
        self._sweep_detector = LiquiditySweepDetector()
        self._fvg_detector = FVGDetector()
        self._ob_detector = OrderBlockDetector()
        self._initial_balance = initial_balance
        self._risk_per_trade_pct = risk_per_trade_pct
        self._execution = execution_engine or ExecutionEngine()
        self._strategy = strategy_engine or PO3StrategyEngine(
            min_rr=min_rr,
            po3_lookback=po3_lookback,
            entry_policy=entry_policy,
            alpha_quality_policy=alpha_quality_policy,
        )
        self._stop_guard = StructuralStopGuard(str(min_stop_ticks))
        self._enable_cost_feasibility_guard = enable_cost_feasibility_guard
        self._cost_guard = ExecutionCostFeasibilityGuard(
            commission_rate=self._execution.commission_rate,
            slippage_rate=self._execution.slippage_pct,
            max_stop_cost_r=max_stop_cost_r,
            min_net_reward_r=min_net_reward_r,
        )
        self._price_step = price_step
        self._pending_order_max_age_bars = pending_order_max_age_bars
        self._pending_order_policy_version = pending_order_policy_version
        self._structural_freshness_policy = StructuralFreshnessPolicy(
            invalidate_on_opposing_mss=invalidate_pending_on_opposing_mss,
            supersede_on_newer_same_side_signal=(
                supersede_pending_on_newer_same_side_signal
            ),
            policy_version=structural_freshness_policy_version,
        )
        self._confluence = confluence_engine or MultiTimeframeConfluenceEngine()
        self._target_selector = LiquidityTargetSelector()
        self._partial_exit_backtester = PartialExitBacktester()
        self._last_exit_policy_reports = {}
        self._last_exit_plans = {}
        self._exit_policies = tuple(exit_policies)
        self._last_cost_rejections: tuple[ExecutionCostRejection, ...] = ()
        self._last_order_expiries: tuple[PendingOrderExpiry, ...] = ()
        self._last_order_invalidations: tuple[PendingOrderInvalidation, ...] = ()
        self._last_alpha_rejections: tuple[AlphaQualityRejection, ...] = ()
        self._last_rr_rejected_keys: tuple[tuple, ...] = ()
        self._require_htf_alignment = require_htf_alignment
        self._require_htf_key_zone_alignment = require_htf_key_zone_alignment
        self._last_diagnostics = {
            "raw_po3_signals": 0,
            "htf_filtered": 0,
            "rr_filtered": 0,
            "stop_filtered": 0,
            "cost_filtered": 0,
            "entry_bar_stop_ambiguities": 0,
            "pending_order_expired": 0,
            "pending_order_invalidated": 0,
            "alpha_filtered": 0,
            "swing_highs": 0,
            "swing_lows": 0,
            "liquidity_sweeps": 0,
            "mss_events": 0,
        }

    def run_backtest(
        self,
        candles: List[Candlestick],
        htf_candles: Optional[List[Candlestick]] = None,
    ) -> BacktestResult:
        self._validate_candles(candles)
        if htf_candles is not None and htf_candles:
            self._validate_candles(htf_candles)

        portfolio = PortfolioTracker(
            initial_balance=self._initial_balance,
            risk_per_trade_pct=self._risk_per_trade_pct,
        )
        pending_orders: List[Order] = []
        expiry_policy = PendingOrderLifecyclePolicy(
            max_pending_bars=self._pending_order_max_age_bars,
            bar_duration=candles[0].available_at - candles[0].event_time,
            policy_version=self._pending_order_policy_version,
        )
        order_expiries: list[PendingOrderExpiry] = []
        order_invalidations: list[PendingOrderInvalidation] = []
        generated: List[TradeSignal] = []
        generated_keys: set[tuple] = set()
        filled_signal_ids: set[str] = set()
        order_sequence = 0
        raw_po3_keys: set[tuple] = set()
        htf_filtered_keys: set[tuple] = set()
        rr_filtered_keys: set[tuple] = set()
        stop_filtered_keys: set[tuple] = set()
        cost_filtered_keys: set[tuple] = set()
        cost_rejections: list[ExecutionCostRejection] = []
        entry_bar_stop_ambiguities = 0
        alpha_rejections: dict[tuple[str, str], AlphaQualityRejection] = {}
        swing_seen: set[SwingPoint] = set()
        sweep_seen: set[LiquiditySweep] = set()
        mss_seen: set[StructureBreak] = set()
        plans_by_policy = {policy: {} for policy in self._exit_policies}
        all_swings = self._swing_detector.detect_swings(candles)
        all_breaks = self._break_detector.detect_breaks(candles, all_swings)
        lifecycle_breaks = list(self._breaks) or all_breaks
        # Derived facts are computed once. Every loop below applies a strict
        # point-in-time cutoff, so later confirmations cannot enter an earlier
        # decision. Sweeps are derived from individual swings here; clustering
        # future swings into a pool would change historical pool composition.
        all_sweeps = self._sweep_detector.detect_sweeps(
            candles, [], all_swings
        )
        all_fvgs = self._fvg_detector.detect_fvgs(candles)
        all_obs = self._ob_detector.detect_order_blocks(candles, all_breaks)
        candle_indexes = {item: item_index for item_index, item in enumerate(candles)}
        derived_htf_swings = (
            self._swing_detector.detect_swings(htf_candles)
            if htf_candles and not self._htf_swings
            else []
        )
        available_htf_swings = list(self._htf_swings) or derived_htf_swings
        derived_htf_breaks = (
            self._break_detector.detect_breaks(htf_candles, derived_htf_swings)
            if htf_candles else []
        )
        derived_htf_fvgs = (
            self._fvg_detector.detect_fvgs(htf_candles) if htf_candles else []
        )
        derived_htf_obs = (
            self._ob_detector.detect_order_blocks(htf_candles, derived_htf_breaks)
            if htf_candles else []
        )

        for index, candle in enumerate(candles):
            # 1. Existing positions are marked/closed only at this closed bar.
            portfolio.update_portfolio(candle)

            # 2. Orders placed on earlier bars may fill at this bar's close.
            still_pending: List[Order] = []
            for pending in pending_orders:
                expiry = expiry_policy.evaluate(pending, candle.available_at)
                if expiry is not None:
                    order_expiries.append(expiry)
                    continue
                invalidation = self._structural_freshness_policy.opposing_mss(
                    pending,
                    lifecycle_breaks,
                    as_of=candle.available_at,
                )
                if invalidation is not None:
                    order_invalidations.append(invalidation)
                    continue
                if portfolio.open_positions:
                    # Keep the single-position invariant even when multiple
                    # pending orders were created before the first fill.
                    continue
                processed, event = self._execution.process_candle(pending, candle)
                if processed.status is OrderStatus.FILLED:
                    position = portfolio.open_position(processed, candle)
                    if event == "ENTRY_BAR_STOP_AMBIGUITY":
                        portfolio.close_position_on_entry_bar(position, candle)
                        entry_bar_stop_ambiguities += 1
                    filled_signal_ids.add(processed.signal_id)
                else:
                    still_pending.append(processed)
            pending_orders = still_pending

            # 3. Only the candle prefix available at this decision is visible.
            prefix = candles[: index + 1]
            confirmed_swings = [
                swing for swing in all_swings
                if swing.confirmed_at <= candle.available_at
            ]
            confirmed_breaks = [
                event for event in all_breaks
                if event.confirmed_at <= candle.available_at
            ]
            step_sweeps = [
                event for event in all_sweeps
                if event.confirmed_at <= candle.available_at
                and index - candle_indexes[event.sweeping_candle]
                <= self._liquidity_lookback
            ]
            step_fvgs = [
                gap for gap in all_fvgs
                if gap.created_at <= candle.available_at
            ]
            step_obs = [
                block for block in all_obs
                if block.created_at <= candle.available_at
            ]
            swing_seen.update(confirmed_swings)
            sweep_seen.update(step_sweeps)
            mss_seen.update(
                event for event in confirmed_breaks
                if event.break_type.value == "MSS"
            )
            signals = self._strategy.generate_signals(
                prefix,
                list(self._sweeps) or step_sweeps,
                list(self._breaks) or confirmed_breaks,
                list(self._fvgs) or step_fvgs,
                list(self._obs) or step_obs,
                as_of=candle.available_at,
            )
            for rejection in getattr(self._strategy, "last_alpha_rejections", ()):
                alpha_rejections[
                    (rejection.candidate_ref, rejection.reason_code)
                ] = rejection
            strategy_raw_keys = getattr(self._strategy, "last_raw_candidate_keys", ())
            strategy_rr_keys = getattr(self._strategy, "last_rr_rejected_keys", ())
            if strategy_raw_keys:
                raw_po3_keys.update(strategy_raw_keys)
                rr_filtered_keys.update(strategy_rr_keys)
            else:
                raw_po3_keys.update(self._signal_key(signal) for signal in signals)
            if not htf_candles:
                accepted = signals
            else:
                accepted = self._confluence.filter_and_score_signals(
                    signals,
                    htf_candles,
                    available_htf_swings,
                    derived_htf_fvgs,
                    derived_htf_obs,
                    require_htf_alignment=self._require_htf_alignment,
                    require_htf_key_zone_alignment=(
                        self._require_htf_key_zone_alignment
                    ),
                    as_of=candle.available_at,
                )
                accepted_keys = {
                    self._signal_key(signal) for signal in accepted
                }
                htf_filtered_keys.update(
                    self._signal_key(signal)
                    for signal in signals
                    if self._signal_key(signal) not in accepted_keys
                )
            risk_approved = []
            for signal in accepted:
                if self._price_step is not None:
                    decision = self._stop_guard.evaluate(signal, self._price_step)
                    if not decision.approved:
                        stop_filtered_keys.add(self._signal_key(signal))
                        continue
                if self._enable_cost_feasibility_guard:
                    cost_decision = self._cost_guard.evaluate(signal)
                    if not cost_decision.approved:
                        rejection_key = self._signal_key(signal)
                        if rejection_key not in cost_filtered_keys:
                            cost_rejections.append(
                                ExecutionCostRejection(
                                    signal_id=PartialExitBacktester.signal_id(signal),
                                    symbol=signal.symbol,
                                    timeframe=signal.timeframe,
                                    decision_time=signal.created_at,
                                    reason_code=cost_decision.reason_code,
                                    estimated_stop_cost_r=cost_decision.estimated_stop_cost_r,
                                    net_reward_r=cost_decision.net_reward_r,
                                    policy_version=cost_decision.policy_version,
                                )
                            )
                        cost_filtered_keys.add(rejection_key)
                        continue
                risk_approved.append(signal)
            accepted = risk_approved

            # 4. Signals become orders only after this candle is closed.
            for signal in accepted:
                if portfolio.open_positions:
                    # Strategy candidates remain observable in diagnostics,
                    # but cannot open a second concurrent position.
                    continue
                key = self._signal_key(signal)
                if key in generated_keys:
                    continue
                generated_keys.add(key)
                generated.append(signal)
                confirmed_pools = self._pool_lifecycle.update_pool_states(
                    self._pool_detector.detect_pools(
                        confirmed_swings, as_of=signal.created_at
                    ),
                    prefix,
                    as_of=signal.created_at,
                )
                plan_key = self._exit_plan_key(signal)
                point_in_time_htf_swings = [
                    item for item in available_htf_swings
                    if item.confirmed_at <= signal.created_at
                ]
                for policy in plans_by_policy:
                    plans_by_policy[policy][plan_key] = self._target_selector.select(
                        signal,
                        swings=confirmed_swings,
                        pools=confirmed_pools,
                        fvgs=step_fvgs,
                        htf_swings=point_in_time_htf_swings,
                        policy=policy,
                        shadow=True,
                        as_of=signal.created_at,
                    )
                retained_pending = []
                for pending in pending_orders:
                    invalidation = (
                        self._structural_freshness_policy.newer_same_side_signal(
                            pending, signal
                        )
                    )
                    if invalidation is None:
                        retained_pending.append(pending)
                    else:
                        order_invalidations.append(invalidation)
                pending_orders = retained_pending
                order_sequence += 1
                pending_orders.append(
                    Order(
                        order_id=f"BT-{order_sequence:08d}",
                        signal_id=(
                            f"{signal.symbol}:{signal.timeframe}:"
                            f"{signal.created_at.isoformat()}:{signal.side.value}:"
                            f"{signal.entry_price!r}:{signal.stop_loss!r}:"
                            f"{signal.take_profit!r}:{signal.setup_type}"
                        ),
                        symbol=signal.symbol,
                        side=signal.side,
                        order_type=OrderType.LIMIT,
                        price=signal.entry_price,
                        stop_loss=signal.stop_loss,
                        take_profit=signal.take_profit,
                        created_at=signal.created_at,
                    )
                )

        positions = portfolio.positions
        metrics = compute_metrics(list(portfolio.history), list(positions))
        comparison_signals = [
            signal for signal in generated
            if PartialExitBacktester.signal_id(signal) in filled_signal_ids
        ]
        comparison_keys = {
            self._exit_plan_key(signal) for signal in comparison_signals
        }
        self._last_exit_policy_reports = (
            {
                policy.value: self._partial_exit_backtester.evaluate(
                    comparison_signals,
                    {
                        key: plan for key, plan in plans.items()
                        if key in comparison_keys
                    },
                    candles,
                )
                for policy, plans in plans_by_policy.items()
            }
            if comparison_signals
            else {}
        )
        self._last_exit_plans = {
            policy.value: {
                key: plan for key, plan in plans.items()
                if key in comparison_keys
            }
            for policy, plans in plans_by_policy.items()
        } if comparison_signals else {}
        self._last_diagnostics = {
            "raw_po3_signals": len(raw_po3_keys),
            "htf_filtered": len(htf_filtered_keys),
            "rr_filtered": len(rr_filtered_keys),
            "stop_filtered": len(stop_filtered_keys),
            "cost_filtered": len(cost_filtered_keys),
            "entry_bar_stop_ambiguities": entry_bar_stop_ambiguities,
            "pending_order_expired": len(order_expiries),
            "pending_order_invalidated": len(order_invalidations),
            "alpha_filtered": len(alpha_rejections),
            "swing_highs": sum(item.swing_type is SwingType.SWING_HIGH for item in swing_seen),
            "swing_lows": sum(item.swing_type is SwingType.SWING_LOW for item in swing_seen),
            "liquidity_sweeps": len(sweep_seen),
            "mss_events": len(mss_seen),
        }
        self._last_cost_rejections = tuple(cost_rejections)
        self._last_order_expiries = tuple(order_expiries)
        self._last_order_invalidations = tuple(order_invalidations)
        self._last_alpha_rejections = tuple(
            sorted(
                alpha_rejections.values(),
                key=lambda item: (
                    item.decision_time,
                    item.candidate_ref,
                    item.reason_code,
                ),
            )
        )
        self._last_rr_rejected_keys = tuple(sorted(rr_filtered_keys, key=repr))
        return BacktestResult(
            metrics=metrics,
            equity_curve=portfolio.history,
            executed_trades=positions,
            generated_signals=tuple(generated),
        )

    @property
    def last_diagnostics(self) -> dict[str, int]:
        return dict(self._last_diagnostics)

    @property
    def last_exit_policy_reports(self) -> dict:
        return dict(self._last_exit_policy_reports)

    @property
    def last_exit_plans(self) -> dict:
        """Return causal immutable plans for research replay observability."""
        return {
            policy: dict(plans)
            for policy, plans in self._last_exit_plans.items()
        }

    @property
    def last_cost_rejections(self) -> tuple[ExecutionCostRejection, ...]:
        return self._last_cost_rejections

    @property
    def last_order_expiries(self) -> tuple[PendingOrderExpiry, ...]:
        return self._last_order_expiries

    @property
    def last_order_invalidations(self) -> tuple[PendingOrderInvalidation, ...]:
        return self._last_order_invalidations

    @property
    def last_alpha_rejections(self) -> tuple[AlphaQualityRejection, ...]:
        return self._last_alpha_rejections

    @property
    def last_rr_rejected_keys(self) -> tuple[tuple, ...]:
        """Return immutable proposal identities rejected by the gross-RR gate."""
        return self._last_rr_rejected_keys

    @staticmethod
    def _exit_plan_key(signal: TradeSignal) -> tuple:
        return PartialExitBacktester.signal_key(signal)

    @staticmethod
    def _signal_key(signal: TradeSignal) -> tuple:
        return (
            signal.symbol,
            signal.timeframe,
            signal.side,
            signal.entry_price,
            signal.stop_loss,
            signal.take_profit,
            signal.created_at,
            signal.setup_type,
        )

    @staticmethod
    def _validate_candles(candles: List[Candlestick]) -> None:
        validation = DataValidator().validate_candlesticks(candles)
        if not validation.is_valid:
            raise ValueError(f"invalid backtest candles: {validation.error_type}")
        if any(
            current.available_at <= previous.available_at
            for previous, current in zip(candles, candles[1:])
        ):
            raise ValueError("backtest candles must be strictly chronological")
