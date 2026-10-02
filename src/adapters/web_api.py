"""Optional FastAPI adapter for the local live dashboard."""

from __future__ import annotations

import asyncio
import csv
import io
import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Optional

from adapters.binance_client import fetch_historical_candles
from adapters.derivatives_launch_status import read_sealed_launch_status
from adapters.derivatives_readiness_status import read_derivatives_readiness_status
from adapters.derivative_data_maturity_status import (
    read_derivative_data_maturity_status,
)
from adapters.live_readiness_path import build_live_readiness_path
from adapters.reliable_altcoin_status import read_reliable_altcoin_status
from adapters.symbol_display import display_symbol

logger = logging.getLogger(__name__)

try:
    from fastapi import FastAPI, WebSocket, WebSocketDisconnect
    from fastapi.responses import FileResponse
    from fastapi.staticfiles import StaticFiles
except ImportError:  # pragma: no cover - optional runtime dependency
    FastAPI = None


def create_app(runner: Any = None):
    if FastAPI is None:
        raise RuntimeError("FastAPI is required for the web dashboard")
    state = {"runner": runner, "task": None}

    @asynccontextmanager
    async def lifespan(_app):
        item = state["runner"]
        if item is not None and (state["task"] is None or state["task"].done()):
            state["task"] = asyncio.create_task(item.run())
        try:
            yield
        finally:
            task = state.get("task")
            if task and not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    app = FastAPI(title="ICT Kings Trading Intelligence", lifespan=lifespan)
    static_dir = Path(__file__).resolve().parents[1] / "web" / "static"
    project_root = Path(__file__).resolve().parents[2]
    static = static_dir / "index.html"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    def current_runner():
        return state["runner"]

    @app.get("/")
    async def index():
        from fastapi.responses import HTMLResponse
        return HTMLResponse(
            static.read_text(encoding="utf-8"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )

    @app.get("/forward")
    async def forward_dashboard():
        from fastapi.responses import HTMLResponse
        return HTMLResponse(
            (static_dir / "forward.html").read_text(encoding="utf-8"),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )

    @app.get("/api/forward-shadow")
    async def forward_shadow_report():
        item = current_runner()
        journal = getattr(item, "journal", None)
        if journal is None or not hasattr(journal, "forward_shadow_report"):
            report = _empty_forward_shadow_report()
        else:
            report = journal.forward_shadow_report()
        sealed_launch = read_sealed_launch_status(
            project_root, now=datetime.now(timezone.utc)
        )
        derivatives_readiness = read_derivatives_readiness_status(
            project_root, now=datetime.now(timezone.utc)
        )
        derivative_data_maturity = read_derivative_data_maturity_status(
            project_root, now=datetime.now(timezone.utc)
        )
        reliable_altcoins = read_reliable_altcoin_status(
            project_root, now=datetime.now(timezone.utc)
        )
        return {
            **report,
            "sealed_launch": sealed_launch,
            "derivatives_readiness": derivatives_readiness,
            "derivative_data_maturity": derivative_data_maturity,
            "reliable_altcoins": reliable_altcoins,
            "live_readiness": build_live_readiness_path(
                checkpoints=report["checkpoints"],
                derivatives=derivatives_readiness,
                sealed_launch=sealed_launch,
                reliable_altcoins=reliable_altcoins,
            ),
        }

    @app.get("/api/status")
    async def status():
        item = current_runner()
        streamer = getattr(item, "streamer", None)
        last_message = getattr(streamer, "last_message_at", None)
        warmup_completed = getattr(item, "warmup_completed_at", None)
        last_scan = getattr(item, "last_scan_at", None)
        notifier = getattr(item, "notifier", None)
        return {"running": bool(getattr(item, "running", False)), "stream_connected": bool(getattr(streamer, "connected", False)), "stream_endpoint": getattr(streamer, "endpoint", None), "stream_error": getattr(streamer, "last_error", None), "reconnect_count": getattr(streamer, "reconnect_count", 0), "raw_message_count": getattr(streamer, "raw_message_count", 0), "last_message_at": last_message.isoformat() if last_message else None, "symbols": list(getattr(streamer, "symbols", ())), "last_scan_at": last_scan.isoformat() if hasattr(last_scan, "isoformat") else last_scan, "warmup_completed_at": warmup_completed.isoformat() if warmup_completed else None, "active_positions": getattr(item, "active_positions_by_symbol", {}), "telegram": {"configured": bool(getattr(notifier, "configured", False)), "last_error": getattr(notifier, "last_error", None)}, "strategy_config": {"min_rr": getattr(item, "min_rr", None), "min_stop_ticks": getattr(item, "min_stop_ticks", None), "htf_interval": getattr(item, "htf_interval", None), "require_htf_alignment": getattr(item, "require_htf_alignment", False)}, "diagnostics": getattr(item, "diagnostics", {})}

    @app.get("/api/signals")
    async def signals():
        item = current_runner()
        journal = getattr(item, "journal", None)
        if journal is not None and hasattr(journal, "all_signals"):
            contexts = _contexts_by_timestamp(item)
            return [{"symbol": row["symbol"], "display_symbol": display_symbol(row["symbol"]), "side": row["direction"], "timeframe": row["timeframe"], "entry_price": row["entry_price"], "stop_loss": row["stop_loss"], "take_profit": row["tp1"], "tp2": row["tp2"], "risk_reward_ratio": row["rr_ratio"], "created_at": row["timestamp"], "status": row["status"], "entry_triggered_at": row["entry_triggered_at"], "notification_status": _notification_status(row["notification_status"]), "notification_error": row["notification_error"], **contexts.get((row["symbol"], row["timestamp"]), {})} for row in journal.all_signals()]
        return [_signal_json(signal, item) for signal in getattr(item, "signal_history", ())]

    @app.get("/api/klines/{symbol}")
    async def klines(symbol: str, interval: str = "15m", limit: int = 100):
        if interval not in {"15m", "1h", "4h", "1d"}:
            return []
        limit = max(1, min(int(limit), 1000))
        item = current_runner()
        candles = list(getattr(item, "candles_by_symbol", {}).get(symbol.upper(), ()))
        candles = [candle for candle in candles if candle.timeframe == interval]
        if not candles:
            try:
                candles = await asyncio.to_thread(
                    fetch_historical_candles,
                    symbol.upper(),
                    interval,
                    limit=limit,
                )
            except Exception as exc:
                logger.warning("Chart kline fallback failed for %s: %s", symbol, exc)
        return [{"time": int(candle.event_time.timestamp()), "open": candle.open, "high": candle.high, "low": candle.low, "close": candle.close} for candle in candles[-limit:]]

    @app.get("/api/export.csv")
    async def export_csv():
        item = current_runner(); journal = getattr(item, "journal", None)
        output = io.StringIO(); writer = csv.writer(output)
        writer.writerow(["id","symbol","timeframe","direction","entry_price","stop_loss","tp1","tp2","rr_ratio","timestamp","status","entry_triggered_at","notification_status"])
        if journal and hasattr(journal, "all_signals"):
            for row in journal.all_signals(5000): writer.writerow([row[k] for k in ("id","symbol","timeframe","direction","entry_price","stop_loss","tp1","tp2","rr_ratio","timestamp","status","entry_triggered_at","notification_status")])
        from fastapi.responses import Response
        return Response(output.getvalue(), media_type="text/csv", headers={"Content-Disposition":"attachment; filename=trade_journal.csv"})

    @app.get("/api/metrics")
    async def metrics():
        item = current_runner()
        metrics = getattr(item, "metrics", {})
        return metrics or _empty_metrics()

    @app.post("/api/control/start")
    async def start():
        item = current_runner()
        if item is None:
            return {"started": False, "error": "runner not configured"}
        if state["task"] is None or state["task"].done():
            state["task"] = asyncio.create_task(item.run())
        return {"started": True}

    @app.post("/api/control/stop")
    async def stop():
        task = state.get("task")
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        return {"stopped": True}

    @app.websocket("/ws/live")
    async def live(websocket: WebSocket):
        await websocket.accept()
        try:
            item = current_runner()
            symbols = list(getattr(item, "symbols", getattr(getattr(item, "streamer", None), "symbols", ())))
            await websocket.send_json({"type": "INIT_STATE", "active_symbols_count": len(symbols), "status": {"symbols": symbols}, "metrics": getattr(item, "metrics", {}) or _empty_metrics()})
            tick = 0
            cached_tickers = []
            while True:
                item = current_runner()
                last_scan = getattr(item, "last_scan_at", None)
                now = datetime.now(timezone.utc)
                next_close = now.replace(minute=(now.minute // 15 + 1) * 15 % 60, second=0, microsecond=0)
                if next_close <= now:
                    next_close += timedelta(hours=1)
                symbols = list(getattr(item, "symbols", getattr(getattr(item, "streamer", None), "symbols", ())))
                candle_store = getattr(item, "candles_by_symbol", {})
                recent_sweep_symbols = {
                    sweep.get("symbol")
                    for sweep in getattr(item, "recent_sweeps", [])[-20:]
                }
                refresh_tickers = tick % 5 == 0 or not cached_tickers
                if refresh_tickers:
                    cached_tickers = []
                    for symbol in symbols:
                        symbol_candles = candle_store.get(symbol, [])
                        price = symbol_candles[-1].close if symbol_candles else None
                        anchor = symbol_candles[-97].close if len(symbol_candles) >= 97 else (
                            symbol_candles[0].close if symbol_candles else None
                        )
                        change = (
                            ((price / anchor) - 1.0) * 100.0
                            if price is not None and anchor not in (None, 0)
                            else None
                        )
                        cached_tickers.append({"symbol": symbol, "display_symbol": display_symbol(symbol), "price": price, "change_24h": change, "status": "Sweep detected" if symbol in recent_sweep_symbols else ("Scanning" if symbol_candles else "Warming up")})
                tick += 1
                streamer = getattr(item, "streamer", None)
                notifier = getattr(item, "notifier", None)
                await websocket.send_json({"type": "status", "status": {"running": bool(getattr(item, "running", False)), "stream_connected": bool(getattr(streamer, "connected", False)), "stream_error": getattr(streamer, "last_error", None), "reconnect_count": getattr(streamer, "reconnect_count", 0), "raw_message_count": getattr(streamer, "raw_message_count", 0), "last_message_at": getattr(streamer, "last_message_at", None).isoformat() if getattr(streamer, "last_message_at", None) else None, "symbols": symbols, "last_scan_at": last_scan.isoformat() if last_scan else None, "warmup_completed_at": getattr(item, "warmup_completed_at", None).isoformat() if getattr(item, "warmup_completed_at", None) else None, "active_positions": getattr(item, "active_positions_by_symbol", {}), "telegram": {"configured": bool(getattr(notifier, "configured", False)), "last_error": getattr(notifier, "last_error", None)}, "diagnostics": getattr(item, "diagnostics", {})}, "metrics": getattr(item, "metrics", {}) or _empty_metrics(), "countdown_seconds": max(0, int((next_close - now).total_seconds())), "tickers": cached_tickers if refresh_tickers else None, "recent_sweeps": _display_items(getattr(item, "recent_sweeps", [])[-5:]), "logs": _display_items(list(getattr(item, "scan_logs", ())[-100:])), "signals": [_signal_json(s, item) for s in getattr(item, "signal_history", ())[-20:]]})
                await asyncio.sleep(1)
        except (WebSocketDisconnect, asyncio.CancelledError):
            return
        except Exception as exc:
            logger.debug("Dashboard WebSocket closed: %s", exc)
            return

    return app


def _empty_metrics() -> dict[str, float | int | None]:
    """Represent an empty journal without presenting illustrative results as real."""
    return {"win_rate": None, "profit_factor": None, "net_profit": None, "max_drawdown_pct": None, "total_trades": 0, "journal_signals": 0}


def _empty_forward_shadow_report() -> dict[str, Any]:
    """Keep the report honest when the app has no configured journal."""
    from adapters.database import SQLiteTradeJournal

    journal = SQLiteTradeJournal(":memory:")
    try:
        return journal.forward_shadow_report()
    finally:
        journal.close()


def _notification_status(value: Any) -> str:
    normalized = str(value or "").upper()
    return normalized if normalized in {"PENDING", "SENT", "FAILED", "UNCERTAIN"} else "NOT_RECORDED"


def _display_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {**item, "display_symbol": display_symbol(item.get("symbol", ""))}
        for item in items
    ]


def _signal_json(signal: Any, runner: Any = None) -> dict[str, Any]:
    context = {}
    if runner is not None:
        key = (
            signal.symbol,
            signal.timeframe,
            signal.side.value,
            signal.created_at,
            signal.setup_type,
        )
        context = getattr(runner, "signal_contexts", {}).get(key, {})
        context = {
            **context,
            **getattr(runner, "notification_statuses", {}).get(key, {}),
        }
    return {"symbol": signal.symbol, "display_symbol": display_symbol(signal.symbol), "side": signal.side.value, "timeframe": signal.timeframe, "entry_price": signal.entry_price, "stop_loss": signal.stop_loss, "take_profit": signal.take_profit_1, "tp2": signal.take_profit_2, "risk_reward_ratio": signal.risk_reward_ratio, "created_at": signal.created_at.isoformat(), "status": getattr(signal.status, "value", signal.status), "confluence_score": getattr(signal, "confluence_score", 0.0), "htf_trend_aligned": getattr(signal, "htf_trend_aligned", False), "htf_key_zone_aligned": getattr(signal, "htf_key_zone_aligned", False), **context}


def _contexts_by_timestamp(runner: Any) -> dict[tuple[str, str], dict[str, Any]]:
    contexts: dict[tuple[str, str], dict[str, Any]] = {}
    if runner is None:
        return contexts
    for signal in getattr(runner, "signal_history", ()):
        key = (
            signal.symbol,
            signal.timeframe,
            signal.side.value,
            signal.created_at,
            signal.setup_type,
        )
        context = getattr(runner, "signal_contexts", {}).get(key, {})
        contexts[(signal.symbol, signal.created_at.isoformat())] = context
    return contexts
