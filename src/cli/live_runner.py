"""Minimal live closed-bar runner wiring adapters to the deterministic engines."""

from __future__ import annotations

import argparse
import asyncio
import logging
from datetime import datetime, timezone
from decimal import Decimal
from math import isfinite
import os
import sys
from time import perf_counter
from typing import List

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from adapters.live_streamer import BinanceKlineStreamer
from adapters.binance_client import fetch_historical_candles, fetch_price_steps
from adapters.telegram_notifier import TelegramNotifier
from data.aggregation import TimeframeAggregator
from engine.imbalance import FVGDetector, OrderBlockDetector
from engine.liquidity import LiquiditySweepDetector
from engine.strategy import PO3StrategyEngine
from engine.strategy import MultiTimeframeConfluenceEngine
from engine.structure import StructureBreakDetector, SwingDetector
from core.domain import Candlestick
from adapters.database import SQLiteTradeJournal
from engine.journal import OutcomeChecker
from risk import StructuralStopGuard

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
        price_steps: dict[str, Decimal] | None = None,
        risk_pct: float = 0.005,
        htf_interval: str = "1h",
        journal=None,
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
        self.risk_pct = risk_pct
        self.htf_interval = htf_interval
        self.journal = journal
        self.outcome_checker = OutcomeChecker(journal) if journal is not None else None
        self.candles_by_symbol: dict[str, List[Candlestick]] = {}
        self.swing_detector = SwingDetector()
        self.break_detector = StructureBreakDetector()
        self.sweep_detector = LiquiditySweepDetector()
        self.fvg_detector = FVGDetector()
        self.ob_detector = OrderBlockDetector()
        self.strategy_by_symbol: dict[str, PO3StrategyEngine] = {}
        self.confluence = MultiTimeframeConfluenceEngine(self.htf_interval)
        self.confluence_engine = self.confluence
        self.aggregator = TimeframeAggregator()
        self._notified: set[tuple] = set()
        self.signal_history = []
        self.signal_contexts: dict[tuple, dict] = {}
        self.notification_statuses: dict[tuple, dict] = {}
        self.startup_notifications: list[tuple[object, str]] = []
        self._notification_tasks: set[asyncio.Task] = set()
        self.scan_logs: list[dict] = []
        self.active_positions_by_symbol: dict[str, int] = {}
        self.metrics: dict = {}
        self.diagnostics: dict = {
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
            "duplicate_suppressed": 0,
            "stale_suppressed": 0,
            "htf_filtered": 0,
            "telegram_sent": 0,
            "telegram_failed": 0,
            "telegram_uncertain": 0,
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
                return symbol, candles, None
            except Exception as exc:  # one failed market must not block all others
                return symbol, [], f"{type(exc).__name__}: {exc}"

        logger.info(
            "Historical warm-up started: %d symbol(s), %d closed bars requested",
            len(self.symbols),
            limit,
        )
        results = await asyncio.gather(*(load(symbol) for symbol in self.symbols))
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
            self._update_diagnostics_for_symbol(symbol, candles)

        self.warmup_completed_at = datetime.now(timezone.utc)
        warmed = sum(bool(items) for items in self.candles_by_symbol.values())
        total = sum(len(items) for items in self.candles_by_symbol.values())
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
        previous = self.diagnostics
        self.diagnostics = {
            "closed_candles": warmup_candles,
            "symbols_with_data": warmup_symbols,
            "swings": sum(item["swings"] for item in self._diagnostics_by_symbol.values()),
            "sweeps": sum(item["sweeps"] for item in self._diagnostics_by_symbol.values()),
            "mss": sum(item["mss"] for item in self._diagnostics_by_symbol.values()),
            "fvgs": sum(item["fvgs"] for item in self._diagnostics_by_symbol.values()),
            "signals": len(self.signal_history),
            "warmup_candles": warmup_candles,
            "warmup_symbols": warmup_symbols,
            "raw_candidates": previous.get("raw_candidates", 0),
            "rr_rejected": previous.get("rr_rejected", 0),
            "stop_rejected": previous.get("stop_rejected", 0),
            "duplicate_suppressed": previous.get("duplicate_suppressed", 0),
            "stale_suppressed": previous.get("stale_suppressed", 0),
            "htf_filtered": previous.get("htf_filtered", 0),
            "telegram_sent": previous.get("telegram_sent", 0),
            "telegram_failed": previous.get("telegram_failed", 0),
            "last_detection_latency_ms": previous.get("last_detection_latency_ms", 0.0),
            "last_delivery_latency_ms": previous.get("last_delivery_latency_ms", 0.0),
        }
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
            htf_candles = self.aggregator.aggregate_candles(
                candles, self.htf_interval
            )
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

    async def _deliver_notification(self, signal, signal_id: str) -> bool:
        delivery_started = perf_counter()
        # At-most-once delivery: after a POST leaves this process, a timeout
        # cannot tell us whether Telegram accepted it. Retrying that ambiguous
        # request creates duplicate messages, so uncertain results are surfaced
        # for audit/manual action and are never re-dispatched automatically.
        sent = await asyncio.to_thread(self.notifier.send_signal, signal)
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
            for signal, signal_id in self.startup_notifications:
                self._schedule_notification(signal, signal_id)
            self.startup_notifications.clear()
            if not self.candles_by_symbol:
                await self.warm_up()
            async for candle in self.streamer.stream():
                candles = self.candles_by_symbol.setdefault(candle.symbol, [])
                if candles and candle.event_time <= candles[-1].event_time:
                    continue
                candles.append(candle)
                candles[:] = candles[-500:]
                self.last_scan_at = candle.available_at
                if self.outcome_checker:
                    self.outcome_checker.process_candle(candle)
                logger.info(
                    "Candle closed. Scanning %d symbols...",
                    len(self.streamer.symbols),
                )
                self.scan_logs.append({"symbol": candle.symbol, "available_at": candle.available_at.isoformat(), "level": "INFO", "message": "Candle closed"})
                swings, breaks, sweeps, fvgs, obs = self._update_diagnostics_for_symbol(
                    candle.symbol, candles
                )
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
                        risk_approved.append(candidate)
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
    parser.add_argument("--risk-pct", type=float, default=0.005)
    parser.add_argument("--htf-interval", choices=["1h", "4h", "1d"], default="1h")
    parser.add_argument("--require-htf-alignment", action="store_true")
    args = parser.parse_args()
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
    journal = SQLiteTradeJournal()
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
        price_steps=price_steps,
        risk_pct=args.risk_pct,
        htf_interval=args.htf_interval,
        require_htf_alignment=args.require_htf_alignment,
        journal=journal,
    )
    try:
        asyncio.run(runner.run())
    except KeyboardInterrupt:
        print("Shutting down live streamer cleanly...")
        logger.info("Live runner stopped")


if __name__ == "__main__":
    main()
