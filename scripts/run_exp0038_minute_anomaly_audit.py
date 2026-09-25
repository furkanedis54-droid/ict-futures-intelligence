"""Run the preregistered outcome-blind RA-02 minute-data anomaly audit."""

from __future__ import annotations

from bisect import bisect_left, insort
from collections import Counter, deque
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
from math import isfinite
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
CONTRACT_PATH = EXPERIMENT / "minute_anomaly_audit_v1.json"
REPORT_PATH = EXPERIMENT / "minute_anomaly_audit_report.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() != timedelta(0):
        raise ValueError("timestamp must be UTC")
    return parsed.astimezone(timezone.utc)


class RollingMedian:
    def __init__(self, size: int) -> None:
        self.size = size
        self.queue: deque[float] = deque()
        self.sorted: list[float] = []

    def add(self, value: float) -> None:
        self.queue.append(value)
        insort(self.sorted, value)
        if len(self.queue) > self.size:
            old = self.queue.popleft()
            self.sorted.pop(bisect_left(self.sorted, old))

    def median(self) -> float:
        count = len(self.sorted)
        middle = count // 2
        if count % 2:
            return self.sorted[middle]
        return (self.sorted[middle - 1] + self.sorted[middle]) / 2.0

    def __len__(self) -> int:
        return len(self.queue)


def audit_dataset(path: Path, symbol: str, policy: dict[str, Any]) -> dict[str, Any]:
    labels = policy["suspect_labels"]
    jump_rule = labels["EXTREME_CLOSE_JUMP"]
    range_rule = labels["EXTREME_INTRABAR_RANGE"]
    lookback = int(jump_rule["lookback_bars"])
    minimum = int(jump_rule["minimum_history_bars"])
    returns = RollingMedian(lookback)
    ranges = RollingMedian(lookback)
    counts: Counter[str] = Counter()
    hard: Counter[str] = Counter()
    examples: list[dict[str, Any]] = []
    extreme_times: set[str] = set()
    suspect_times: set[str] = set()
    previous_time: datetime | None = None
    previous_close: Decimal | None = None
    previous_ohlc: tuple[Decimal, ...] | None = None
    stale_run = 0
    rows = 0
    first_event: str | None = None
    last_event: str | None = None

    with path.open("r", encoding="utf-8", newline="") as handle:
        for row_number, row in enumerate(csv.DictReader(handle), start=2):
            rows += 1
            row_labels: list[str] = []
            try:
                event = parse_utc(row["timestamp"])
                available = parse_utc(row["available_at"])
                values = [Decimal(row[key]) for key in ("open", "high", "low", "close", "volume")]
                open_, high, low, close, volume = values
                if any(not isfinite(float(value)) for value in values):
                    raise ValueError("nonfinite")
            except (KeyError, ValueError, InvalidOperation):
                hard["MALFORMED_OR_NONFINITE"] += 1
                continue
            event_text = event.isoformat().replace("+00:00", "Z")
            first_event = first_event or event_text
            last_event = event_text
            if min(open_, high, low, close) <= 0:
                hard["NON_POSITIVE_PRICE"] += 1
            if high < max(open_, close) or low > min(open_, close) or high < low:
                hard["OHLC_ENVELOPE_INVALID"] += 1
            if volume < 0:
                hard["NEGATIVE_VOLUME"] += 1
            elif volume == 0:
                counts["ZERO_VOLUME"] += 1
                row_labels.append("ZERO_VOLUME")
            if available != event + timedelta(minutes=1):
                hard["AVAILABILITY_MISMATCH"] += 1
            if previous_time is not None:
                if event == previous_time:
                    hard["DUPLICATE_TIMESTAMP"] += 1
                elif event < previous_time:
                    hard["OUT_OF_ORDER_TIMESTAMP"] += 1
                elif event != previous_time + timedelta(minutes=1):
                    hard["TIMESTAMP_GAP"] += 1
                if previous_close is not None and previous_close > 0:
                    open_gap = abs(float(open_ / previous_close - 1))
                    close_return = abs(float(close / previous_close - 1))
                    range_fraction = float((high - low) / previous_close)
                    if open_gap >= float(labels["OPEN_DISCONTINUITY"]["absolute_open_to_previous_close_fraction_gte"]):
                        counts["OPEN_DISCONTINUITY"] += 1
                        row_labels.append("OPEN_DISCONTINUITY")
                    if len(returns) >= minimum:
                        baseline = returns.median()
                        if (
                            close_return >= float(jump_rule["absolute_close_return_gte"])
                            and baseline > 0
                            and close_return >= float(jump_rule["trailing_median_multiple_gte"]) * baseline
                        ):
                            counts["EXTREME_CLOSE_JUMP"] += 1
                            row_labels.append("EXTREME_CLOSE_JUMP")
                            extreme_times.add(event_text)
                    if len(ranges) >= minimum:
                        baseline = ranges.median()
                        if (
                            range_fraction >= float(range_rule["range_over_previous_close_gte"])
                            and baseline > 0
                            and range_fraction >= float(range_rule["trailing_median_multiple_gte"]) * baseline
                        ):
                            counts["EXTREME_INTRABAR_RANGE"] += 1
                            row_labels.append("EXTREME_INTRABAR_RANGE")
                            extreme_times.add(event_text)
                    returns.add(close_return)
                    ranges.add(range_fraction)
            ohlc = (open_, high, low, close)
            stale_run = stale_run + 1 if ohlc == previous_ohlc else 1
            if stale_run == int(labels["STALE_OHLC_RUN"]["consecutive_identical_ohlc_bars_gte"]):
                counts["STALE_OHLC_RUN"] += 1
                row_labels.append("STALE_OHLC_RUN")
            if row_labels and len(examples) < 25:
                examples.append({
                    "row": row_number,
                    "event_time": event_text,
                    "labels": row_labels,
                })
            if row_labels:
                suspect_times.add(event_text)
            previous_time = event
            previous_close = close
            previous_ohlc = ohlc

    try:
        display_path = path.relative_to(ROOT).as_posix()
    except ValueError:
        display_path = path.as_posix()
    return {
        "symbol": symbol,
        "path": display_path,
        "sha256": sha256(path),
        "rows": rows,
        "first_event_time": first_event,
        "last_event_time": last_event,
        "hard_fail_counts": dict(sorted(hard.items())),
        "hard_fail_total": sum(hard.values()),
        "suspect_label_counts": dict(sorted(counts.items())),
        "suspect_label_total": sum(counts.values()),
        "suspect_timestamps": sorted(suspect_times),
        "extreme_timestamps": sorted(extreme_times),
        "examples": examples,
    }


def build_report() -> dict[str, Any]:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    manifest_path = ROOT / contract["input_cohort_manifest"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    per_symbol: dict[str, Any] = {}
    timestamp_symbols: dict[str, list[str]] = {}
    for symbol in manifest["selection"]["symbols"]:
        dataset = manifest["datasets"][symbol]
        result = audit_dataset(ROOT / dataset["path"], symbol, contract)
        if result["sha256"] != dataset["sha256"]:
            result["hard_fail_counts"]["DATASET_HASH_MISMATCH"] = 1
            result["hard_fail_total"] += 1
        for timestamp in result.pop("extreme_timestamps"):
            timestamp_symbols.setdefault(timestamp, []).append(symbol)
        per_symbol[symbol] = result
    isolated = [
        {"event_time": timestamp, "symbol": symbols[0]}
        for timestamp, symbols in sorted(timestamp_symbols.items())
        if len(symbols) == 1
    ]
    aggregate_hard = Counter()
    aggregate_suspect = Counter()
    for result in per_symbol.values():
        aggregate_hard.update(result["hard_fail_counts"])
        aggregate_suspect.update(result["suspect_label_counts"])
    aggregate_suspect["ISOLATED_COHORT_EXTREME"] = len(isolated)
    hard_total = sum(aggregate_hard.values())
    return {
        "schema_version": 1,
        "risk_package": "RA-02",
        "experiment_id": "EXP-0038",
        "status": "VALID_WITH_SUSPECT_LABELS" if hard_total == 0 else "BLOCKED_HARD_DATA_FAILURE",
        "authority": "OFFLINE_DATA_QUALITY_ONLY",
        "contract_path": CONTRACT_PATH.relative_to(ROOT).as_posix(),
        "contract_sha256": sha256(CONTRACT_PATH),
        "input_manifest_path": manifest_path.relative_to(ROOT).as_posix(),
        "input_manifest_sha256": sha256(manifest_path),
        "symbols": len(per_symbol),
        "rows": sum(item["rows"] for item in per_symbol.values()),
        "hard_fail_counts": dict(sorted(aggregate_hard.items())),
        "hard_fail_total": hard_total,
        "suspect_label_counts": dict(sorted(aggregate_suspect.items())),
        "suspect_label_total": sum(aggregate_suspect.values()),
        "isolated_extreme_examples": isolated[:50],
        "per_symbol": per_symbol,
        "raw_rows_deleted_or_rewritten": False,
        "outcomes_computed": False,
        "pnl_computed": False,
        "strategy_decisions_changed": False,
        "production_authorized": False,
        "next_gate": "RA-03_EXPERIMENT_FAMILY_AND_INTERACTION_FREEZE" if hard_total == 0 else "REPAIR_AND_REVERSION_DATASET",
        "limitations": contract["limitations"],
    }


def main() -> None:
    report = build_report()
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "status": report["status"],
        "symbols": report["symbols"],
        "rows": report["rows"],
        "hard_fail_total": report["hard_fail_total"],
        "suspect_label_counts": report["suspect_label_counts"],
    }, indent=2))


if __name__ == "__main__":
    main()
