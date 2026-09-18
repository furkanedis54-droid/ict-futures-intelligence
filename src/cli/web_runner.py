"""Start the local FastAPI dashboard."""
import argparse
from datetime import datetime, timedelta, timezone
import logging
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
_SRC_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _SRC_ROOT not in sys.path:
    sys.path.insert(0, _SRC_ROOT)

from adapters.web_api import create_app
from adapters.binance_client import fetch_price_steps
from adapters.database import SQLiteTradeJournal
from adapters.live_streamer import BinanceLiveStreamer
from adapters.telegram_notifier import TelegramNotifier
from core.domain import Candlestick, SignalSide, TradeSignal
from cli.live_runner import LiveRunner

logger = logging.getLogger(__name__)

def build_app(*, top_volume: int = 50, interval: str = "15m", htf_interval: str = "1h", min_rr: float = 1.5, min_stop_ticks: float = 3.0, risk_pct: float = 0.005, require_htf_alignment: bool = False, send_test_signal: bool = False):
    journal = SQLiteTradeJournal()
    try:
        symbols = BinanceLiveStreamer.top_volume_symbols(top_volume)
    except Exception as exc:
        logger.warning("Symbol discovery failed; falling back to BTCUSDT: %s", exc)
        symbols = ["BTCUSDT"]
    try:
        price_steps = fetch_price_steps(symbols)
    except Exception as exc:
        logger.warning("Price precision discovery failed; using safe display fallback: %s", exc)
        price_steps = {}
    runner = LiveRunner(BinanceLiveStreamer(symbols[0], interval, symbols=symbols), TelegramNotifier(price_steps=price_steps), journal=journal, min_rr=min_rr, min_stop_ticks=min_stop_ticks, price_steps=price_steps, risk_pct=risk_pct, htf_interval=htf_interval, require_htf_alignment=require_htf_alignment)
    if send_test_signal:
        now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        candle = Candlestick("BTCUSDT", "15m", now - timedelta(minutes=15), now, 100.0, 101.0, 99.0, 100.5, 10.0)
        signal = TradeSignal("BTCUSDT", "15m", SignalSide.BUY, 100.0, 99.0, 102.0, 2.0, candle, now)
        runner.signal_history.append(signal)
        signal_id = journal.save_signal(signal)
        runner.last_scan_at = now
        runner.scan_logs.append({"symbol": "BTCUSDT", "available_at": now.isoformat(), "message": "Mock test signal injected"})
        runner.startup_notifications.append((signal, signal_id))
    return create_app(runner)

app = create_app()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-volume", type=int, default=50, help="Top N liquid symbols; 0 explicitly scans every active USDT pair")
    parser.add_argument("--interval", choices=["15m", "1h", "4h", "1d"], default="15m")
    parser.add_argument("--htf-interval", choices=["1h", "4h", "1d"], default="1h")
    parser.add_argument("--min-rr", type=float, default=1.5)
    parser.add_argument("--min-stop-ticks", type=float, default=3.0)
    parser.add_argument("--risk-pct", type=float, default=0.005)
    parser.add_argument("--require-htf-alignment", action="store_true")
    parser.add_argument("--send-test-signal", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    app = build_app(top_volume=args.top_volume, interval=args.interval, htf_interval=args.htf_interval, min_rr=args.min_rr, min_stop_ticks=args.min_stop_ticks, risk_pct=args.risk_pct, require_htf_alignment=args.require_htf_alignment, send_test_signal=args.send_test_signal)
    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("Install fastapi and uvicorn to run the dashboard") from exc
    uvicorn.run(app, host="127.0.0.1", port=8000)
