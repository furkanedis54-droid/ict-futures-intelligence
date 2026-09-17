"""Start the local FastAPI dashboard."""
import argparse
from datetime import datetime, timedelta, timezone
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from adapters.web_api import create_app
from adapters.database import SQLiteTradeJournal
from adapters.live_streamer import BinanceLiveStreamer
from adapters.telegram_notifier import TelegramNotifier
from core.domain import Candlestick, SignalSide, TradeSignal
from cli.live_runner import LiveRunner

def build_app(send_test_signal: bool = False):
    journal = SQLiteTradeJournal()
    runner = LiveRunner(BinanceLiveStreamer("BTCUSDT", "15m"), TelegramNotifier(), journal=journal)
    if send_test_signal:
        now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        candle = Candlestick("BTCUSDT", "15m", now - timedelta(minutes=15), now, 100.0, 101.0, 99.0, 100.5, 10.0)
        signal = TradeSignal("BTCUSDT", "15m", SignalSide.BUY, 100.0, 99.0, 102.0, 2.0, candle, now)
        runner.signal_history.append(signal)
        journal.save_signal(signal)
        runner.last_scan_at = now
        runner.scan_logs.append({"symbol": "BTCUSDT", "available_at": now.isoformat(), "message": "Mock test signal injected"})
        runner.notifier.send_signal(signal)
    return create_app(runner)

app = build_app()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--send-test-signal", action="store_true")
    args = parser.parse_args()
    app = build_app(args.send_test_signal)
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("Install fastapi and uvicorn to run the dashboard") from exc
    uvicorn.run(app, host="127.0.0.1", port=8000)
