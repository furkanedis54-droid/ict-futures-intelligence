"""Optional FastAPI adapter for the local live dashboard."""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

try:
    from fastapi import FastAPI, WebSocket, WebSocketDisconnect
    from fastapi.responses import FileResponse
except ImportError:  # pragma: no cover - optional runtime dependency
    FastAPI = None


def create_app(runner: Any = None):
    if FastAPI is None:
        raise RuntimeError("FastAPI is required for the web dashboard")
    app = FastAPI(title="ICT Futures Intelligence")
    state = {"runner": runner, "task": None}
    static = Path(__file__).resolve().parents[1] / "web" / "static" / "index.html"

    def current_runner():
        return state["runner"]

    @app.get("/")
    async def index():
        return FileResponse(static)

    @app.get("/api/status")
    async def status():
        item = current_runner()
        return {"running": bool(getattr(item, "running", False)), "symbols": list(getattr(getattr(item, "streamer", None), "symbols", ())), "last_scan_at": getattr(item, "last_scan_at", None)}

    @app.get("/api/signals")
    async def signals():
        item = current_runner()
        return [_signal_json(signal) for signal in getattr(item, "signal_history", ())]

    @app.get("/api/metrics")
    async def metrics():
        item = current_runner()
        return getattr(item, "metrics", {})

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
            while True:
                item = current_runner()
                last_scan = getattr(item, "last_scan_at", None)
                await websocket.send_json({"type": "status", "status": {"running": bool(getattr(item, "running", False)), "symbols": list(getattr(getattr(item, "streamer", None), "symbols", ())), "last_scan_at": last_scan.isoformat() if last_scan else None}, "signals": [_signal_json(s) for s in getattr(item, "signal_history", ())[-10:]]})
                await asyncio.sleep(1)
        except (WebSocketDisconnect, asyncio.CancelledError):
            return

    return app


def _signal_json(signal: Any) -> dict[str, Any]:
    return {"symbol": signal.symbol, "side": signal.side.value, "entry_price": signal.entry_price, "stop_loss": signal.stop_loss, "take_profit": signal.take_profit, "risk_reward_ratio": signal.risk_reward_ratio, "created_at": signal.created_at.isoformat()}
