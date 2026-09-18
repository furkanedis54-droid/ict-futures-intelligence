"""Thread-safe SQLite trade journal with delivery and entry lifecycle facts."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any


class SQLiteTradeJournal:
    def __init__(self, path: str | Path = "data/trade_journal.sqlite3") -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self._lock = RLock()
        self._initialize()

    def _initialize(self) -> None:
        with self._lock:
            self.connection.execute(
                """CREATE TABLE IF NOT EXISTS signals (
                    id TEXT PRIMARY KEY,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL DEFAULT '15m',
                    direction TEXT NOT NULL,
                    entry_price REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    tp1 REAL NOT NULL,
                    tp2 REAL NOT NULL,
                    rr_ratio REAL NOT NULL,
                    timestamp TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('PENDING','WIN','LOSS','EXPIRED')),
                    entry_triggered_at TEXT,
                    observed_bars INTEGER NOT NULL DEFAULT 0,
                    notification_status TEXT NOT NULL DEFAULT 'PENDING',
                    notification_error TEXT,
                    notified_at TEXT
                )"""
            )
            existing = {
                row["name"]
                for row in self.connection.execute("PRAGMA table_info(signals)")
            }
            migrations = {
                "entry_triggered_at": "TEXT",
                "timeframe": "TEXT NOT NULL DEFAULT '15m'",
                "observed_bars": "INTEGER NOT NULL DEFAULT 0",
                "notification_status": "TEXT NOT NULL DEFAULT 'UNKNOWN'",
                "notification_error": "TEXT",
                "notified_at": "TEXT",
            }
            for name, definition in migrations.items():
                if name not in existing:
                    self.connection.execute(
                        f"ALTER TABLE signals ADD COLUMN {name} {definition}"
                    )
            self.connection.commit()

    def save_signal(self, signal: Any) -> str:
        signal_id, _inserted = self.save_signal_if_new(signal)
        return signal_id

    def save_signal_if_new(self, signal: Any) -> tuple[str, bool]:
        """Atomically persist a setup and report whether this call claimed it."""
        signal_id = (
            f"{signal.symbol}:{signal.timeframe}:"
            f"{signal.created_at.isoformat()}:{signal.side.value}"
        )
        with self._lock:
            cursor = self.connection.execute(
                """INSERT OR IGNORE INTO signals (
                    id, symbol, timeframe, direction, entry_price, stop_loss, tp1, tp2,
                    rr_ratio, timestamp, status, notification_status
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    signal_id,
                    signal.symbol,
                    signal.timeframe,
                    signal.side.value,
                    signal.entry_price,
                    signal.stop_loss,
                    signal.take_profit_1,
                    signal.take_profit_2,
                    signal.risk_reward_ratio,
                    signal.created_at.isoformat(),
                    "PENDING",
                    "PENDING",
                ),
            )
            self.connection.commit()
        return signal_id, cursor.rowcount == 1

    def pending_signals(self) -> list[sqlite3.Row]:
        with self._lock:
            return list(
                self.connection.execute(
                    "SELECT * FROM signals WHERE status='PENDING' ORDER BY timestamp"
                )
            )

    def all_signals(self, limit: int = 500) -> list[sqlite3.Row]:
        limit = max(1, min(int(limit), 5000))
        with self._lock:
            return list(
                self.connection.execute(
                    "SELECT * FROM signals ORDER BY timestamp DESC LIMIT ?", (limit,)
                )
            )

    def update_status(self, signal_id: str, status: str) -> None:
        if status not in {"PENDING", "WIN", "LOSS", "EXPIRED"}:
            raise ValueError("invalid signal status")
        with self._lock:
            self.connection.execute(
                "UPDATE signals SET status=? WHERE id=?", (status, signal_id)
            )
            self.connection.commit()

    def record_observation(self, signal_id: str) -> int:
        with self._lock:
            self.connection.execute(
                "UPDATE signals SET observed_bars=observed_bars+1 WHERE id=?",
                (signal_id,),
            )
            self.connection.commit()
            row = self.connection.execute(
                "SELECT observed_bars FROM signals WHERE id=?", (signal_id,)
            ).fetchone()
            return int(row[0]) if row else 0

    def mark_entry_triggered(self, signal_id: str, timestamp: datetime) -> None:
        with self._lock:
            self.connection.execute(
                """UPDATE signals
                   SET entry_triggered_at=COALESCE(entry_triggered_at, ?)
                   WHERE id=?""",
                (timestamp.isoformat(), signal_id),
            )
            self.connection.commit()

    def mark_notification(
        self,
        signal_id: str,
        *,
        sent: bool | None = None,
        status: str | None = None,
        error: str | None = None,
        notified_at: datetime | None = None,
    ) -> None:
        resolved_status = status or ("SENT" if sent else "FAILED")
        if resolved_status not in {"SENT", "FAILED", "UNCERTAIN"}:
            raise ValueError("invalid notification status")
        with self._lock:
            self.connection.execute(
                """UPDATE signals SET notification_status=?, notification_error=?,
                   notified_at=? WHERE id=?""",
                (
                    resolved_status,
                    None if resolved_status == "SENT" else (error or "Unknown delivery failure")[:500],
                    notified_at.isoformat() if resolved_status == "SENT" and notified_at else None,
                    signal_id,
                ),
            )
            self.connection.commit()

    def metrics(self) -> dict[str, float | int]:
        with self._lock:
            total, wins, losses = self.connection.execute(
                """SELECT COUNT(*), SUM(status='WIN'), SUM(status='LOSS')
                   FROM signals"""
            ).fetchone()
        total = int(total or 0)
        wins = int(wins or 0)
        losses = int(losses or 0)
        resolved = wins + losses
        return {
            "total_trades": resolved,
            "winning_trades": wins,
            "losing_trades": losses,
            "win_rate": wins / resolved if resolved else 0.0,
            "journal_signals": total,
        }

    def close(self) -> None:
        with self._lock:
            self.connection.close()
