"""Read-only concurrent WebSocket capacity probe for provisional shards."""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import tracemalloc

import websockets


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from adapters.live_streamer import BinanceKlineStreamer


def _atomic_write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def validate_plan(payload: dict) -> tuple[tuple[str, tuple[str, ...]], ...]:
    if payload.get("mode") != "PROVISIONAL_SHARD_PLAN_NOT_DEPLOYED":
        raise ValueError("capacity probe requires a non-deployed shard plan")
    authority = payload.get("authority")
    if not isinstance(authority, dict) or any(authority.values()):
        raise ValueError("shard plan has unsafe authority")
    maximum = int(payload.get("maximum_symbols_per_shard", 0))
    if maximum <= 0:
        raise ValueError("invalid shard maximum")
    result = []
    seen: set[str] = set()
    for item in payload.get("shards", []):
        shard_id = str(item.get("shard_id", ""))
        symbols = tuple(str(value).strip().upper() for value in item.get("symbols", []))
        if not shard_id or not symbols or len(symbols) > maximum:
            raise ValueError("invalid shard membership")
        if any(not symbol for symbol in symbols) or seen.intersection(symbols):
            raise ValueError("shard symbols must be non-empty and disjoint")
        seen.update(symbols)
        result.append((shard_id, symbols))
    if sum(len(symbols) for _, symbols in result) != int(
        payload.get("provisional_symbol_count", -1)
    ):
        raise ValueError("shard membership does not reconcile")
    return tuple(result)


async def _probe_one(
    shard_id: str, symbols: tuple[str, ...], duration_seconds: float
) -> dict:
    streamer = BinanceKlineStreamer(
        symbols[0], "1h", symbols=list(symbols), futures=True
    )
    started = time.perf_counter()
    messages = 0
    observed: set[str] = set()
    unexpected: set[str] = set()
    async with websockets.connect(
        streamer.endpoint,
        open_timeout=20,
        close_timeout=10,
        ping_interval=20,
        ping_timeout=20,
        max_queue=4096,
    ) as connection:
        connected_after = time.perf_counter() - started
        deadline = time.monotonic() + duration_seconds
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                payload = json.loads(
                    await asyncio.wait_for(connection.recv(), timeout=min(remaining, 5.0))
                )
            except asyncio.TimeoutError:
                continue
            messages += 1
            stream = str(payload.get("stream", ""))
            symbol = stream.split("@", 1)[0].upper() if "@" in stream else ""
            if symbol in symbols:
                observed.add(symbol)
            elif symbol:
                unexpected.add(symbol)
    return {
        "shard_id": shard_id,
        "configured_symbols": len(symbols),
        "endpoint_chars": len(streamer.endpoint),
        "connect_seconds": connected_after,
        "observation_seconds": duration_seconds,
        "message_count": messages,
        "observed_symbol_count": len(observed),
        "unexpected_symbols": sorted(unexpected),
        "status": "PASS" if messages > 0 and not unexpected else "FAIL",
    }


async def _run(plan: dict, duration_seconds: float) -> dict:
    shards = validate_plan(plan)
    tracemalloc.start()
    cpu_started = time.process_time()
    wall_started = time.perf_counter()
    results = await asyncio.gather(
        *(_probe_one(shard_id, symbols, duration_seconds) for shard_id, symbols in shards),
        return_exceptions=True,
    )
    current_bytes, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    normalized = []
    for (shard_id, symbols), result in zip(shards, results, strict=True):
        if isinstance(result, BaseException):
            normalized.append({
                "shard_id": shard_id,
                "configured_symbols": len(symbols),
                "status": "FAIL",
                "error_type": type(result).__name__,
                "error": str(result),
            })
        else:
            normalized.append(result)
    passed = all(item["status"] == "PASS" for item in normalized)
    return {
        "schema_version": 1,
        "mode": "READ_ONLY_WEBSOCKET_CAPACITY_PROBE",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "status": "PASS" if passed else "FAIL",
        "wall_seconds": time.perf_counter() - wall_started,
        "cpu_seconds": time.process_time() - cpu_started,
        "traced_current_bytes": current_bytes,
        "traced_peak_bytes": peak_bytes,
        "shards": normalized,
        "authority": {
            "persistent_collection": False,
            "strategy_decisions": False,
            "paper_orders": False,
            "real_order_submission": False,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--plan",
        default="artifacts/universe/reliable-altcoin-shard-plan-latest.json",
    )
    parser.add_argument("--duration-seconds", type=float, default=20.0)
    parser.add_argument(
        "--output",
        default="artifacts/universe/reliable-altcoin-capacity-probe-latest.json",
    )
    args = parser.parse_args(argv)
    if not 5.0 <= args.duration_seconds <= 120.0:
        parser.error("--duration-seconds must be between 5 and 120")
    plan = json.loads((ROOT / args.plan).read_text(encoding="utf-8"))
    report = asyncio.run(_run(plan, args.duration_seconds))
    _atomic_write(ROOT / args.output, report)
    print(json.dumps(report, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
