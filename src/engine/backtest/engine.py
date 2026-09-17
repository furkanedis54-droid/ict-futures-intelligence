"""One-candle-at-a-time deterministic backtest orchestration."""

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
    TradeSignal,
)
from data.validation import DataValidator
from engine.strategy import MultiTimeframeConfluenceEngine, PO3StrategyEngine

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
    ) -> None:
        self._sweeps = tuple(sweeps)
        self._breaks = tuple(breaks)
        self._fvgs = tuple(fvgs)
        self._obs = tuple(obs)
        self._htf_swings = tuple(htf_swings)
        self._initial_balance = initial_balance
        self._risk_per_trade_pct = risk_per_trade_pct
        self._execution = execution_engine or ExecutionEngine()
        self._strategy = strategy_engine or PO3StrategyEngine()
        self._confluence = confluence_engine or MultiTimeframeConfluenceEngine()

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

        for index, candle in enumerate(candles):
            # 1. Existing positions are marked/closed only at this closed bar.
            portfolio.update_portfolio(candle)

            # 2. Orders placed on earlier bars may fill at this bar's close.
            still_pending: List[Order] = []
            for pending in pending_orders:
                processed, _event = self._execution.process_candle(pending, candle)
                if processed.status is OrderStatus.FILLED:
                    portfolio.open_position(processed, candle)
                else:
                    still_pending.append(processed)
            pending_orders = still_pending

            # 3. Only the candle prefix available at this decision is visible.
            prefix = candles[: index + 1]
            signals = self._strategy.generate_signals(
                prefix,
                list(self._sweeps),
                list(self._breaks),
                list(self._fvgs),
                list(self._obs),
                as_of=candle.available_at,
            )
            if not htf_candles:
                accepted = signals
            else:
                accepted = self._confluence.filter_and_score_signals(
                    signals,
                    htf_candles,
                    list(self._htf_swings),
                    list(self._fvgs),
                    list(self._obs),
                    require_htf_alignment=True,
                    as_of=candle.available_at,
                )

            # 4. Signals become orders only after this candle is closed.
            for signal in accepted:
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
        return BacktestResult(
            metrics=metrics,
            equity_curve=portfolio.history,
            executed_trades=positions,
            generated_signals=tuple(generated),
        )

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
