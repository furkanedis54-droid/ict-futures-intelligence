"""Materialize the frozen EXP-0038 multi-symbol USD-M 1m cohort."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

try:
    from scripts.fetch_binance_data import fetch_klines_between, write_csv
except ModuleNotFoundError:
    from fetch_binance_data import fetch_klines_between, write_csv


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
CONTRACT_PATH = EXPERIMENT / "minute_cohort_v1.json"
DEFAULT_MANIFEST = EXPERIMENT / "minute_cohort_manifest_v1.json"
DEFAULT_DATA_DIR = ROOT / "data/exp0038_usdm_1m_v1"
ONE_MINUTE = timedelta(minutes=1)


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be UTC")
    return parsed.astimezone(timezone.utc)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def audit_csv(path: Path, start: datetime, end: datetime) -> dict[str, Any]:
    expected_rows = int((end - start) / ONE_MINUTE)
    rows = duplicates = gaps = malformed = negative_volume = out_of_order = 0
    previous: datetime | None = None
    first: datetime | None = None
    last: datetime | None = None
    seen: set[datetime] = set()
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        required = {"timestamp", "open", "high", "low", "close", "volume", "available_at"}
        if set(reader.fieldnames or ()) != required:
            raise ValueError(f"unexpected CSV fields: {reader.fieldnames}")
        for row in reader:
            rows += 1
            try:
                event_time = parse_utc(row["timestamp"])
                available_at = parse_utc(row["available_at"])
                open_price = Decimal(row["open"])
                high = Decimal(row["high"])
                low = Decimal(row["low"])
                close = Decimal(row["close"])
                volume = Decimal(row["volume"])
            except (ValueError, InvalidOperation, TypeError):
                malformed += 1
                continue
            if not (low <= open_price <= high and low <= close <= high) or available_at != event_time + ONE_MINUTE:
                malformed += 1
            if volume < 0:
                negative_volume += 1
            if event_time in seen:
                duplicates += 1
            seen.add(event_time)
            if previous is not None:
                if event_time < previous:
                    out_of_order += 1
                elif event_time > previous + ONE_MINUTE:
                    gaps += int((event_time - previous) / ONE_MINUTE) - 1
            first = first or event_time
            last = event_time
            previous = event_time
    exact_window = first == start and last == end - ONE_MINUTE and rows == expected_rows
    valid = exact_window and not any((duplicates, gaps, malformed, negative_volume, out_of_order))
    try:
        reported_path = path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        reported_path = path.resolve().as_posix()
    return {
        "path": reported_path,
        "sha256": sha256(path),
        "rows": rows,
        "expected_rows": expected_rows,
        "first_event_time": first.isoformat().replace("+00:00", "Z") if first else None,
        "last_event_time": last.isoformat().replace("+00:00", "Z") if last else None,
        "duplicates": duplicates,
        "missing_minutes": gaps,
        "out_of_order": out_of_order,
        "malformed_rows": malformed,
        "negative_volume_rows": negative_volume,
        "exact_window": exact_window,
        "valid": valid,
    }


def materialize(
    contract: dict[str, Any],
    data_dir: Path,
    *,
    refresh: bool = False,
    workers: int = 2,
) -> dict[str, Any]:
    start = parse_utc(contract["window"]["start_utc"])
    end = parse_utc(contract["window"]["end_utc"])
    symbols = tuple(contract["selection"]["symbols"])
    completed: dict[str, Any] = {}
    data_dir.mkdir(parents=True, exist_ok=True)

    def acquire(symbol: str) -> tuple[str, dict[str, Any]]:
        output = data_dir / f"{symbol.lower()}_usdm_1m.csv"
        audit = audit_csv(output, start, end) if output.exists() and not refresh else None
        if audit is None or not audit["valid"]:
            rows = fetch_klines_between(symbol, "1m", start, end, market="usdm")
            temporary = output.with_suffix(".csv.tmp")
            write_csv(rows, temporary, "1m")
            audit = audit_csv(temporary, start, end)
            if not audit["valid"]:
                temporary.unlink(missing_ok=True)
                raise RuntimeError(f"quality gate failed for {symbol}: {audit}")
            os.replace(temporary, output)
            audit = audit_csv(output, start, end)
        return symbol, audit

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(acquire, symbol): symbol for symbol in symbols}
        for index, future in enumerate(as_completed(futures), start=1):
            symbol, audit = future.result()
            completed[symbol] = audit
            print(f"[{index:02d}/{len(symbols)}] {symbol}: {audit['rows']} valid rows", flush=True)
    datasets = {symbol: completed[symbol] for symbol in symbols}
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "cohort_id": contract["contract_id"],
        "status": "MATERIALIZED_VALID" if all(item["valid"] for item in datasets.values()) else "INVALID",
        "authority": "RESEARCH_DATA_ONLY",
        "materialized_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "contract_path": CONTRACT_PATH.relative_to(ROOT).as_posix(),
        "contract_sha256": sha256(CONTRACT_PATH),
        "venue": contract["venue"],
        "timeframe": contract["timeframe"],
        "window": contract["window"],
        "selection": contract["selection"],
        "datasets": datasets,
        "outcomes_computed": False,
        "strategy_decisions_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args(argv)
    try:
        args.data_dir.resolve().relative_to(ROOT.resolve())
        args.manifest.resolve().relative_to(ROOT.resolve())
    except ValueError:
        parser.error("data directory and manifest must remain inside the repository")
    if args.manifest.exists():
        parser.error("manifest already exists; the materialized cohort is immutable")
    if not 1 <= args.workers <= 3:
        parser.error("workers must be between 1 and 3 to respect the public API budget")
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    try:
        manifest = materialize(
            contract,
            args.data_dir,
            refresh=args.refresh,
            workers=args.workers,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"acquisition failed: {exc}", file=sys.stderr)
        return 1
    temporary = args.manifest.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, args.manifest)
    print(f"wrote immutable manifest to {args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
