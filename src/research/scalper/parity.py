from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
import json
from pathlib import Path
from typing import Any, Iterable

from .models import ParityStatus


EXACT_FIELDS = {
    "symbol",
    "bar_index",
    "time_close",
    "event_time",
    "available_time",
    "decision_time",
    "event_type",
    "entity_id",
    "directional_state",
    "regime_epoch",
    "volatility_state",
    "shock",
    "setup",
    "direction",
    "quality",
    "plan_id",
    "target_id",
    "status",
    "bars_to_outcome",
    "s15_publication_time",
    "s1h_publication_time",
    "last_15m_high_id",
    "last_15m_low_id",
    "last_15m_high_class",
    "last_15m_low_class",
    "active_15m_highs",
    "active_15m_lows",
    "latest_bull_bos_id",
    "latest_bear_bos_id",
    "setup_a_state",
    "setup_a_id",
    "setup_b_state",
    "setup_b_id",
}
PRICE_FIELDS = {"open", "high", "low", "close", "entry", "stop", "target", "micro_upper", "micro_lower", "last_15m_high", "last_15m_low"}
RATIO_FIELDS = {"atr_fast", "atr_slow", "vr", "de", "s15_de", "long_db", "short_db", "rvol", "net_rr"}


@dataclass(frozen=True, slots=True)
class ParityMismatch:
    row_key: str
    field: str
    pine_value: str
    python_value: str
    reason: str


@dataclass(frozen=True, slots=True)
class ParityReport:
    status: ParityStatus
    compared_rows: int
    mismatches: tuple[ParityMismatch, ...]
    price_tolerance: float
    ratio_tolerance: float

    def to_mapping(self) -> dict[str, Any]:
        return {
            "status": self.status.value,
            "compared_rows": self.compared_rows,
            "mismatch_count": len(self.mismatches),
            "price_tolerance": self.price_tolerance,
            "ratio_tolerance": self.ratio_tolerance,
            "mismatches": [asdict(mismatch) for mismatch in self.mismatches],
        }


def load_csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _key(row: dict[str, str], fields: tuple[str, ...]) -> str:
    return "|".join(row.get(field, "") for field in fields)


def compare_rows(
    pine_rows: Iterable[dict[str, str]],
    python_rows: Iterable[dict[str, str]],
    *,
    key_fields: tuple[str, ...],
    tick_size: float,
    ratio_tolerance: float = 1e-9,
) -> ParityReport:
    mismatches: list[ParityMismatch] = []
    pine: dict[str, dict[str, str]] = {}
    python: dict[str, dict[str, str]] = {}
    for side, rows, indexed in (("Pine", pine_rows, pine), ("Python", python_rows, python)):
        for row in rows:
            row_key = _key(row, key_fields)
            if row_key in indexed:
                mismatches.append(ParityMismatch(row_key, "ROW", "DUPLICATE" if side == "Pine" else "PRESENT", "DUPLICATE" if side == "Python" else "PRESENT", f"duplicate {side} key"))
            else:
                indexed[row_key] = row
    for row_key in sorted(pine.keys() | python.keys()):
        if row_key not in pine:
            mismatches.append(ParityMismatch(row_key, "ROW", "MISSING", "PRESENT", "extra Python row"))
            continue
        if row_key not in python:
            mismatches.append(ParityMismatch(row_key, "ROW", "PRESENT", "MISSING", "missing Python row"))
            continue
        left, right = pine[row_key], python[row_key]
        for field in sorted(set(left) | set(right)):
            pine_value, python_value = left.get(field, ""), right.get(field, "")
            if pine_value == python_value:
                continue
            if field in PRICE_FIELDS | RATIO_FIELDS:
                try:
                    tolerance = tick_size if field in PRICE_FIELDS else ratio_tolerance
                    if abs(float(pine_value) - float(python_value)) <= tolerance + 1e-12:
                        continue
                except (TypeError, ValueError):
                    pass
            mismatches.append(ParityMismatch(row_key, field, pine_value, python_value, "exact mismatch" if field in EXACT_FIELDS else "numeric/string mismatch"))
    status = ParityStatus.REAL_PINE_PARITY_PASS if not mismatches else ParityStatus.REAL_PINE_PARITY_FAIL
    return ParityReport(status, len(pine.keys() | python.keys()), tuple(mismatches), tick_size, ratio_tolerance)


def write_parity_report(path: Path, report: ParityReport) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.to_mapping(), sort_keys=True, indent=2) + "\n", encoding="utf-8")
