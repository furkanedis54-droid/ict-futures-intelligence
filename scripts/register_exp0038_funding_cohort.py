"""Materialize and validate the frozen EXP-0038 USD-M funding cohort."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
CONTRACT_PATH = EXPERIMENT / "funding_cohort_v1.json"
DEFAULT_MANIFEST = EXPERIMENT / "funding_cohort_manifest_v1.json"
DEFAULT_DATA_DIR = ROOT / "data/exp0038_usdm_funding_v1"
ENDPOINT = "https://fapi.binance.com/fapi/v1/fundingRate"
CSV_FIELDS = ("funding_time", "funding_rate", "mark_price")


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be UTC")
    return parsed.astimezone(timezone.utc)


def iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_funding_between(
    symbol: str,
    start: datetime,
    end: datetime,
    *,
    max_attempts: int = 5,
) -> list[dict[str, str]]:
    if not symbol or symbol.upper() != symbol:
        raise ValueError("symbol must be uppercase")
    if start.tzinfo is None or start.utcoffset() != timedelta(0):
        raise ValueError("start must be UTC")
    if end.tzinfo is None or end.utcoffset() != timedelta(0) or start >= end:
        raise ValueError("end must be later UTC")
    cursor = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    rows: dict[int, dict[str, str]] = {}
    while cursor < end_ms:
        query = urlencode({
            "symbol": symbol,
            "startTime": cursor,
            "endTime": end_ms - 1,
            "limit": 1000,
        })
        request = Request(
            f"{ENDPOINT}?{query}",
            headers={"User-Agent": "ict-futures-intelligence/1.0"},
        )
        payload: Any = None
        for attempt in range(max_attempts):
            try:
                with urlopen(request, timeout=30) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                break
            except HTTPError as exc:
                retryable = exc.code in {418, 429} or exc.code >= 500
                if not retryable or attempt + 1 == max_attempts:
                    raise
                retry_after = exc.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else min(2 ** attempt, 16)
            except (URLError, TimeoutError, OSError):
                if attempt + 1 == max_attempts:
                    raise
                delay = min(2 ** attempt, 16)
            time.sleep(delay)
        if not isinstance(payload, list):
            raise ValueError("Binance funding response must be a list")
        if not payload:
            break
        last_time: int | None = None
        for item in payload:
            if not isinstance(item, dict):
                raise ValueError("malformed funding row")
            funding_time = int(item["fundingTime"])
            last_time = funding_time
            if cursor <= funding_time < end_ms:
                rows[funding_time] = {
                    "funding_time": iso(datetime.fromtimestamp(funding_time / 1000, tz=timezone.utc)),
                    "funding_rate": str(item["fundingRate"]),
                    "mark_price": str(item["markPrice"]),
                }
        if last_time is None:
            break
        next_cursor = last_time + 1
        if next_cursor <= cursor:
            raise RuntimeError("funding pagination did not advance")
        cursor = next_cursor
        if len(payload) < 1000:
            break
        time.sleep(0.15)
    return [rows[key] for key in sorted(rows)]


def write_csv(rows: list[dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def audit_csv(path: Path, start: datetime, end: datetime, max_gap_hours: int) -> dict[str, Any]:
    rows = duplicates = out_of_order = malformed = non_positive_mark = 0
    seen: set[datetime] = set()
    times: list[datetime] = []
    previous: datetime | None = None
    maximum_gap = 0.0
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != CSV_FIELDS:
            raise ValueError(f"unexpected funding CSV fields: {reader.fieldnames}")
        for row in reader:
            rows += 1
            try:
                funding_time = parse_utc(row["funding_time"])
                rate = Decimal(row["funding_rate"])
                mark = Decimal(row["mark_price"])
                if not math.isfinite(float(rate)) or not math.isfinite(float(mark)):
                    raise ValueError("nonfinite")
            except (KeyError, ValueError, InvalidOperation):
                malformed += 1
                continue
            if not start <= funding_time < end:
                malformed += 1
            if mark <= 0:
                non_positive_mark += 1
            if funding_time in seen:
                duplicates += 1
            seen.add(funding_time)
            if previous is not None:
                if funding_time < previous:
                    out_of_order += 1
                else:
                    maximum_gap = max(maximum_gap, (funding_time - previous).total_seconds() / 3600)
            previous = funding_time
            times.append(funding_time)
    first_gap = (times[0] - start).total_seconds() / 3600 if times else float("inf")
    last_gap = (end - times[-1]).total_seconds() / 3600 if times else float("inf")
    coverage_valid = max(first_gap, last_gap, maximum_gap) <= max_gap_hours
    valid = rows > 0 and coverage_valid and not any(
        (duplicates, out_of_order, malformed, non_positive_mark)
    )
    try:
        display_path = path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        display_path = path.resolve().as_posix()
    return {
        "path": display_path,
        "sha256": sha256(path),
        "rows": rows,
        "first_funding_time": iso(times[0]) if times else None,
        "last_funding_time": iso(times[-1]) if times else None,
        "first_boundary_gap_hours": round(first_gap, 6),
        "last_boundary_gap_hours": round(last_gap, 6),
        "maximum_internal_gap_hours": round(maximum_gap, 6),
        "duplicates": duplicates,
        "out_of_order": out_of_order,
        "malformed_or_nonfinite_rows": malformed,
        "non_positive_mark_price_rows": non_positive_mark,
        "coverage_valid": coverage_valid,
        "valid": valid,
    }


def materialize(contract: dict[str, Any], data_dir: Path) -> dict[str, Any]:
    start = parse_utc(contract["window"]["start_utc"])
    end = parse_utc(contract["window"]["end_utc"])
    max_gap = int(contract["window"]["maximum_boundary_or_internal_gap_hours"])
    datasets: dict[str, Any] = {}
    for index, symbol in enumerate(contract["selection"]["symbols"], start=1):
        output = data_dir / f"{symbol.lower()}_funding.csv"
        rows = fetch_funding_between(symbol, start, end)
        temporary = output.with_suffix(".csv.tmp")
        write_csv(rows, temporary)
        audit = audit_csv(temporary, start, end, max_gap)
        if not audit["valid"]:
            temporary.unlink(missing_ok=True)
            raise RuntimeError(f"funding quality gate failed for {symbol}: {audit}")
        os.replace(temporary, output)
        datasets[symbol] = audit_csv(output, start, end, max_gap)
        print(f"[{index:02d}/10] {symbol}: {datasets[symbol]['rows']} valid funding rows", flush=True)
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "cohort_id": contract["contract_id"],
        "status": "MATERIALIZED_VALID",
        "authority": "RESEARCH_DATA_ONLY",
        "materialized_at": iso(datetime.now(timezone.utc)),
        "contract_path": CONTRACT_PATH.relative_to(ROOT).as_posix(),
        "contract_sha256": sha256(CONTRACT_PATH),
        "venue": contract["venue"],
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
    args = parser.parse_args(argv)
    for path in (args.data_dir, args.manifest):
        try:
            path.resolve().relative_to(ROOT.resolve())
        except ValueError:
            parser.error("outputs must remain inside the repository")
    if args.manifest.exists():
        parser.error("manifest already exists; funding cohort is immutable")
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    try:
        manifest = materialize(contract, args.data_dir)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, RuntimeError) as exc:
        print(f"funding acquisition failed: {exc}", file=sys.stderr)
        return 1
    temporary = args.manifest.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, args.manifest)
    print(f"wrote immutable manifest to {args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
