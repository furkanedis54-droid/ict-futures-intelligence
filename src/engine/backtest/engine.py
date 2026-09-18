"""One-candle-at-a-time deterministic backtest orchestration."""

from decimal import Decimal
from typing import List, Optional, Sequence

from core.domain import (
    BacktestResult,
    Candlestick,
    FairValueGap,
    LiquiditySweep,
    Order,
    OrderStatus,
    OrderType,
    OrderBlock,
    StructureBreak,
    SwingPoint,
    SwingType,
    TradeSignal,
)
from data.validation import DataValidator
from engine.strategy import MultiTimeframeConfluenceEngine, PO3StrategyEngine
from engine.imbalance import FVGDetector, OrderBlockDetector
from engine.liquidity import LiquidityPoolDetector, LiquiditySweepDetector
from engine.structure import StructureBreakDetector, SwingDetector
from risk import StructuralStopGuard

from .execution import ExecutionEngine
from .metrics import compute_metrics
from .portfolio import PortfolioTracker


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
        swing_left: int = 2,
        swing_right: int = 2,
        liquidity_lookback: int = 50,
        po3_lookback: int = 20,
        min_rr: float = 1.5,
        min_stop_ticks: float = 3.0,
        price_step: Decimal | float | str | None = None,
    ) -> None:
        if not isinstance(require_htf_alignment, bool):
            raise TypeError("require_htf_alignment must be a bool")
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
        self._sweep_detector = LiquiditySweepDetector()
        self._fvg_detector = FVGDetector()
        self._ob_detector = OrderBlockDetector()
        self._initial_balance = initial_balance
        self._risk_per_trade_pct = risk_per_trade_pct
        self._execution = execution_engine or ExecutionEngine()
        self._strategy = strategy_engine or PO3StrategyEngine(
            min_rr=min_rr,
            po3_lookback=po3_lookback,
        )
        self._stop_guard = StructuralStopGuard(str(min_stop_ticks))
        self._price_step = price_step
        self._confluence = confluence_engine or MultiTimeframeConfluenceEngine()
        self._require_htf_alignment = require_htf_alignment
        self._last_diagnostics = {
            "raw_po3_signals": 0,
            "htf_filtered": 0,
            "rr_filtered": 0,
            "stop_filtered": 0,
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
        generated: List[TradeSignal] = []
        generated_keys: set[tuple] = set()
        order_sequence = 0
        raw_po3_keys: set[tuple] = set()
        htf_filtered_keys: set[tuple] = set()
        rr_filtered_keys: set[tuple] = set()
        stop_filtered_keys: set[tuple] = set()
        swing_seen: set[SwingPoint] = set()
        sweep_seen: set[LiquiditySweep] = set()
        mss_seen: set[StructureBreak] = set()
        all_swings = self._swing_detector.detect_swings(candles)
        all_breaks = self._break_detector.detect_breaks(candles, all_swings)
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

        for index, candle in enumerate(candles):
            # 1. Existing positions are marked/closed only at this closed bar.
            portfolio.update_portfolio(candle)

            # 2. Orders placed on earlier bars may fill at this bar's close.
            still_pending: List[Order] = []
            for pending in pending_orders:
                if portfolio.open_positions:
                    # Keep the single-position invariant even when multiple
                    # pending orders were created before the first fill.
                    continue
                processed, _event = self._execution.process_candle(pending, candle)
                if processed.status is OrderStatus.FILLED:
                    portfolio.open_position(processed, candle)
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
                    list(self._fvgs),
                    list(self._obs),
                    require_htf_alignment=self._require_htf_alignment,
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
            if self._price_step is not None:
                risk_approved = []
                for signal in accepted:
                    decision = self._stop_guard.evaluate(signal, self._price_step)
                    if decision.approved:
                        risk_approved.append(signal)
                    else:
                        stop_filtered_keys.add(self._signal_key(signal))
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
                order_sequence += 1
                pending_orders.append(
                    Order(
                        order_id=f"BT-{order_sequence:08d}",
                        signal_id=(
                            f"{signal.symbol}:{signal.timeframe}:"
                            f"{signal.created_at.isoformat()}:{signal.side.value}"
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
        self._last_diagnostics = {
            "raw_po3_signals": len(raw_po3_keys),
            "htf_filtered": len(htf_filtered_keys),
            "rr_filtered": len(rr_filtered_keys),
            "stop_filtered": len(stop_filtered_keys),
            "swing_highs": sum(item.swing_type is SwingType.SWING_HIGH for item in swing_seen),
            "swing_lows": sum(item.swing_type is SwingType.SWING_LOW for item in swing_seen),
            "liquidity_sweeps": len(sweep_seen),
            "mss_events": len(mss_seen),
        }
        return BacktestResult(
            metrics=metrics,
            equity_curve=portfolio.history,
            executed_trades=positions,
            generated_signals=tuple(generated),
        )

    @property
    def last_diagnostics(self) -> dict[str, int]:
        return dict(self._last_diagnostics)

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
