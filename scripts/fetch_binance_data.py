"""Download closed Binance spot or USD-M klines into the causal CSV format.

The Binance public REST endpoint returns candle open times and OHLCV values.
This script deliberately derives ``available_at`` from the open time plus the
interval duration and excludes a candle whose close boundary is still in the
future at download time.
"""

import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


API_URLS = {
    "spot": "https://api.binance.com/api/v3/klines",
    "usdm": "https://fapi.binance.com/fapi/v1/klines",
}
INTERVALS = {
    "1m": timedelta(minutes=1),
    "15m": timedelta(minutes=15),
    "1h": timedelta(hours=1),
    "4h": timedelta(hours=4),
    "1d": timedelta(days=1),
}
CSV_FIELDS = (
    "timestamp",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "available_at",
)


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fetch closed historical Binance kline data."
    )
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--market", choices=tuple(API_URLS), default="spot")
    parser.add_argument("--interval", choices=tuple(INTERVALS), default="1h")
    parser.add_argument("--days", type=int, default=60)
    parser.add_argument("--output", default="data/btc_1h.csv")
    return parser


def fetch_klines(
    symbol: str,
    interval: str,
    days: int,
    *,
    market: str = "spot",
    now: datetime | None = None,
) -> list[list[Any]]:
    """Fetch closed klines in chronological order using REST pagination."""
    if not symbol or symbol.upper() != symbol:
        raise ValueError("symbol must be a non-empty uppercase Binance symbol")
    if interval not in INTERVALS:
        raise ValueError(f"unsupported interval: {interval}")
    if market not in API_URLS:
        raise ValueError(f"unsupported market: {market}")
    if not isinstance(days, int) or isinstance(days, bool) or days <= 0:
        raise ValueError("days must be a positive integer")
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None or current.utcoffset() != timedelta(0):
        raise ValueError("now must be timezone-aware UTC")
    start = current - timedelta(days=days)
    return fetch_klines_between(
        symbol,
        interval,
        start,
        current,
        market=market,
    )


def fetch_klines_between(
    symbol: str,
    interval: str,
    start: datetime,
    end: datetime,
    *,
    market: str = "spot",
    max_attempts: int = 4,
) -> list[list[Any]]:
    """Fetch a fixed UTC half-open interval of fully closed klines."""
    if not symbol or symbol.upper() != symbol:
        raise ValueError("symbol must be a non-empty uppercase Binance symbol")
    if interval not in INTERVALS:
        raise ValueError(f"unsupported interval: {interval}")
    if market not in API_URLS:
        raise ValueError(f"unsupported market: {market}")
    if not isinstance(max_attempts, int) or isinstance(max_attempts, bool) or max_attempts < 1:
        raise ValueError("max_attempts must be a positive integer")
    for name, value in (("start", start), ("end", end)):
        if value.tzinfo is None or value.utcoffset() != timedelta(0):
            raise ValueError(f"{name} must be timezone-aware UTC")
    if start >= end:
        raise ValueError("start must be earlier than end")

    duration = INTERVALS[interval]
    start_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    duration_ms = int(duration.total_seconds() * 1000)
    if start_ms % duration_ms or end_ms % duration_ms:
        raise ValueError("start and end must align to interval boundaries")
    cursor = start_ms
    rows: list[list[Any]] = []
    seen_open_times: set[int] = set()
    limit = 1500 if market == "usdm" else 1000

    while cursor < end_ms:
        query = urlencode(
            {
                "symbol": symbol,
                "interval": interval,
                "startTime": cursor,
                "endTime": end_ms - 1,
                "limit": limit,
            }
        )
        request = Request(
            f"{API_URLS[market]}?{query}",
            headers={"User-Agent": "ict-futures-intelligence/1.0"},
        )
        for attempt in range(max_attempts):
            try:
                with urlopen(request, timeout=30) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as exc:
                retryable = exc.code == 429 or exc.code >= 500
                if not retryable or attempt + 1 == max_attempts:
                    raise
            except (URLError, TimeoutError, OSError):
                if attempt + 1 == max_attempts:
                    raise
            time.sleep(min(2 ** attempt, 8))
        if not isinstance(payload, list):
            raise ValueError("Binance response must be a kline list")
        if not payload:
            break

        last_open_ms: int | None = None
        for item in payload:
            if not isinstance(item, list) or len(item) < 6:
                raise ValueError("Binance returned a malformed kline")
            open_ms = int(item[0])
            last_open_ms = open_ms
            close_boundary_ms = open_ms + duration_ms
            if (
                start_ms <= open_ms < end_ms
                and close_boundary_ms <= end_ms
                and open_ms not in seen_open_times
            ):
                rows.append(item)
                seen_open_times.add(open_ms)
        if last_open_ms is None:
            break
        next_cursor = last_open_ms + duration_ms
        if next_cursor <= cursor:
            raise RuntimeError("Binance pagination did not advance")
        cursor = next_cursor
        if len(payload) < limit:
            break
        time.sleep(0.1)

    rows.sort(key=lambda item: int(item[0]))
    return rows


def write_csv(
    rows: list[list[Any]],
    output: Path,
    interval: str,
) -> None:
    duration = INTERVALS[interval]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for item in rows:
            open_time = datetime.fromtimestamp(
                int(item[0]) / 1000, tz=timezone.utc
            )
            available_at = open_time + duration
            writer.writerow(
                {
                    "timestamp": _iso(open_time),
                    "open": item[1],
                    "high": item[2],
                    "low": item[3],
                    "close": item[4],
                    "volume": item[5],
                    "available_at": _iso(available_at),
                }
            )


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def main(argv: list[str] | None = None) -> int:
    args = create_parser().parse_args(argv)
    try:
        rows = fetch_klines(
            args.symbol, args.interval, args.days, market=args.market
        )
        write_csv(rows, Path(args.output), args.interval)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"fetch failed: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {len(rows)} closed candles to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
