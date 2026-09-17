"""Small SQLite trade-journal adapter."""
from __future__ import annotations
import sqlite3
from pathlib import Path
from typing import Any


class SQLiteTradeJournal:
    def __init__(self, path: str | Path = "data/trade_journal.sqlite3") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("""CREATE TABLE IF NOT EXISTS signals (
            id TEXT PRIMARY KEY, symbol TEXT NOT NULL, direction TEXT NOT NULL,
            entry_price REAL NOT NULL, stop_loss REAL NOT NULL, tp1 REAL NOT NULL,
            tp2 REAL NOT NULL, rr_ratio REAL NOT NULL, timestamp TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('PENDING','WIN','LOSS','EXPIRED'))
        )""")
        self.connection.commit()

    def save_signal(self, signal: Any) -> str:
        signal_id = f"{signal.symbol}:{signal.timeframe}:{signal.created_at.isoformat()}:{signal.side.value}"
        self.connection.execute("INSERT OR IGNORE INTO signals VALUES (?,?,?,?,?,?,?,?,?,?)", (
            signal_id, signal.symbol, signal.side.value, signal.entry_price,
            signal.stop_loss, signal.take_profit, getattr(signal, "take_profit_2", signal.take_profit),
            signal.risk_reward_ratio, signal.created_at.isoformat(), signal.status.value,
        ))
        self.connection.commit()
        return signal_id

    def pending_signals(self) -> list[sqlite3.Row]:
        return list(self.connection.execute("SELECT * FROM signals WHERE status='PENDING' ORDER BY timestamp"))

    def all_signals(self) -> list[sqlite3.Row]:
        return list(self.connection.execute("SELECT * FROM signals ORDER BY timestamp DESC"))

    def update_status(self, signal_id: str, status: str) -> None:
        if status not in {"PENDING", "WIN", "LOSS", "EXPIRED"}:
            raise ValueError("invalid signal status")
        self.connection.execute("UPDATE signals SET status=? WHERE id=?", (status, signal_id))
        self.connection.commit()

    def metrics(self) -> dict[str, float | int]:
        total, wins, losses = self.connection.execute("SELECT COUNT(*), SUM(status='WIN'), SUM(status='LOSS') FROM signals").fetchone()
        total = int(total or 0); wins = int(wins or 0); losses = int(losses or 0)
        return {"total_trades": wins + losses, "winning_trades": wins, "losing_trades": losses, "win_rate": wins / (wins + losses) if wins + losses else 0.0}

    def close(self) -> None:
        self.connection.close()
