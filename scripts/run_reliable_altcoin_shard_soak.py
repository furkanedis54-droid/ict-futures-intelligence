"""Run the isolated, no-order reliable-altcoin WebSocket/storage soak."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
import uuid

import websockets


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
SCRIPTS = ROOT / "scripts"
for entry in (SRC, SCRIPTS):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from adapters.live_streamer import BinanceKlineStreamer
from adapters.operational_telemetry import collect_process_metrics
from data.reliable_altcoin_soak import evaluate_shard_soak, load_shard_soak_policy, stream_silence_requires_reconnect
from probe_reliable_altcoin_shards import validate_plan


def _atomic_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _load_or_freeze_plan(source: Path, lock: Path) -> dict:
    proposed = json.loads(source.read_text(encoding="utf-8"))
    validate_plan(proposed)
    canonical = json.dumps(proposed, sort_keys=True, separators=(",", ":")).encode()
    digest = hashlib.sha256(canonical).hexdigest()
    if lock.exists():
        frozen = json.loads(lock.read_text(encoding="utf-8"))
        validate_plan(frozen["plan"])
        return frozen
    frozen = {"schema_version": 1, "frozen_at": datetime.now(timezone.utc).isoformat(), "plan_sha256": digest, "plan": proposed,
              "authority": {"strategy_decisions": False, "paper_orders": False, "real_order_submission": False}}
    _atomic_write(lock, frozen)
    return frozen


def _open_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS closed_h1 (symbol TEXT NOT NULL, close_time_ms INTEGER NOT NULL, open TEXT NOT NULL, high TEXT NOT NULL, low TEXT NOT NULL, close TEXT NOT NULL, volume TEXT NOT NULL, observed_at TEXT NOT NULL, PRIMARY KEY(symbol, close_time_ms))")
    db.commit()
    return db


def _read_samples(path: Path) -> list[dict]:
    if not path.exists():
        return []
    result = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            result.append(json.loads(line))
    return result


class StreamSilenceTimeout(RuntimeError):
    """A connected socket stopped delivering market-data messages."""


async def run(args) -> int:
    policy, raw = load_shard_soak_policy(ROOT / args.config)
    frozen = _load_or_freeze_plan(ROOT / args.plan, ROOT / raw["plan_lock_path"])
    shards = validate_plan(frozen["plan"])
    symbols = {symbol for _, members in shards for symbol in members}
    events_path = ROOT / raw["events_path"]
    report_path = ROOT / raw["report_path"]
    db_path = ROOT / raw["database_path"]
    db = _open_db(db_path)
    last_seen: dict[str, float] = {}
    message_counts = {symbol: 0 for symbol in symbols}
    unexpected: set[str] = set()
    counters = {"connections": 0, "reconnects": 0, "errors": 0, "silence_reconnects": 0}
    stop = asyncio.Event()
    started = time.monotonic()
    duration = args.duration_seconds
    interval = args.attestation_seconds or policy.attestation_interval_seconds
    run_id = uuid.uuid4().hex

    async def stream(shard_id: str, members: tuple[str, ...]) -> None:
        backoff = policy.reconnect_backoff_seconds
        shard_connections = 0
        while not stop.is_set():
            streamer = BinanceKlineStreamer(members[0], "1h", symbols=list(members), futures=True)
            try:
                async with websockets.connect(streamer.endpoint, open_timeout=20, close_timeout=10, ping_interval=20, ping_timeout=20, max_queue=8192) as socket:
                    counters["connections"] += 1
                    if shard_connections:
                        counters["reconnects"] += 1
                    shard_connections += 1
                    backoff = policy.reconnect_backoff_seconds
                    last_message_at = time.monotonic()
                    while not stop.is_set():
                        try:
                            raw_message = await asyncio.wait_for(socket.recv(), timeout=5)
                        except asyncio.TimeoutError:
                            if stream_silence_requires_reconnect(
                                last_message_monotonic=last_message_at,
                                now_monotonic=time.monotonic(),
                                threshold_seconds=policy.stream_silence_reconnect_seconds,
                            ):
                                raise StreamSilenceTimeout(f"{shard_id} stream became silent")
                            continue
                        last_message_at = time.monotonic()
                        payload = json.loads(raw_message)
                        stream_name = str(payload.get("stream", ""))
                        symbol = stream_name.split("@", 1)[0].upper() if "@" in stream_name else ""
                        if symbol not in symbols:
                            if symbol:
                                unexpected.add(symbol)
                            continue
                        last_seen[symbol] = time.monotonic()
                        message_counts[symbol] += 1
                        kline = (payload.get("data") or {}).get("k") or {}
                        if kline.get("x") is True:
                            db.execute("INSERT OR IGNORE INTO closed_h1 VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (symbol, int(kline["T"]), str(kline["o"]), str(kline["h"]), str(kline["l"]), str(kline["c"]), str(kline["v"]), datetime.now(timezone.utc).isoformat()))
                            db.commit()
            except asyncio.CancelledError:
                raise
            except StreamSilenceTimeout:
                counters["silence_reconnects"] += 1
                try:
                    await asyncio.wait_for(stop.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
            except Exception:
                counters["errors"] += 1
                try:
                    await asyncio.wait_for(stop.wait(), timeout=backoff)
                except asyncio.TimeoutError:
                    pass
                backoff = min(backoff * 2, policy.maximum_reconnect_backoff_seconds)

    async def attest() -> None:
        while not stop.is_set():
            now_mono = time.monotonic()
            observed = {symbol for symbol, seen in last_seen.items() if now_mono - seen <= policy.symbol_stale_after_seconds}
            metrics = collect_process_metrics(os.getpid())
            closed = int(db.execute("SELECT COUNT(*) FROM closed_h1").fetchone()[0])
            sample = {
                "schema_version": 1, "observed_at": datetime.now(timezone.utc).isoformat(),
                "run_id": run_id,
                "plan_sha256": frozen["plan_sha256"], "configured_symbol_count": len(symbols),
                "symbol_coverage": len(observed) / len(symbols), "stale_or_unseen_symbols": sorted(symbols - observed),
                "message_count": sum(message_counts.values()), "unexpected_symbol_count": len(unexpected),
                "connection_count": counters["connections"], "reconnect_count": counters["reconnects"],
                "connection_error_count": counters["errors"], "silence_reconnect_count": counters["silence_reconnects"],
                "closed_h1_rows": closed,
                "database_bytes": db_path.stat().st_size if db_path.exists() else 0,
                "rest_request_count": 0, "rss_bytes": metrics.get("rss_bytes", 0), "handle_count": metrics.get("handle_count", 0),
                "authority": "OBSERVATION_ONLY", "real_order_submission": False,
            }
            events_path.parent.mkdir(parents=True, exist_ok=True)
            with events_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(sample, separators=(",", ":")) + "\n")
            report = evaluate_shard_soak(_read_samples(events_path), configured_symbols=len(symbols), policy=policy)
            report.update({"generated_at": sample["observed_at"], "plan_sha256": frozen["plan_sha256"], "latest": sample})
            _atomic_write(report_path, report)
            if duration is not None and now_mono - started >= duration:
                stop.set()
                return
            try:
                await asyncio.wait_for(stop.wait(), timeout=interval)
            except asyncio.TimeoutError:
                pass

    tasks = [asyncio.create_task(stream(shard, members)) for shard, members in shards]
    tasks.append(asyncio.create_task(attest()))
    try:
        await stop.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        db.close()
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/operations/reliable_altcoin_shard_soak_v1.json")
    parser.add_argument("--plan", default="artifacts/universe/reliable-altcoin-shard-plan-latest.json")
    parser.add_argument("--duration-seconds", type=float)
    parser.add_argument("--attestation-seconds", type=float)
    args = parser.parse_args(argv)
    return asyncio.run(run(args))


if __name__ == "__main__":
    raise SystemExit(main())
