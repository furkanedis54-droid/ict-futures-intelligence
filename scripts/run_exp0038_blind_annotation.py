"""Outcome-blind EXP-0038 session and liquidity-event annotation.

This research utility intentionally computes no entries, stops, targets, PnL,
MFE, MAE, or future-return labels. It has no runtime strategy authority.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from statistics import median
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

try:
    from scripts.validate_exp0038_definitions import session_bounds_utc
except ModuleNotFoundError:  # Direct ``python scripts/...`` execution.
    from validate_exp0038_definitions import session_bounds_utc


DATA_PATH = Path("data/btc_1m.csv")
DEFINITIONS_PATH = Path(
    "experiments/EXP-0038-trader-intraday-playbook-specification/definitions_v1.json"
)


@dataclass(frozen=True, slots=True)
class MinuteBar:
    event_time: datetime
    available_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal = Decimal("0")


@dataclass(frozen=True, slots=True)
class SessionRange:
    interpretation_id: str
    local_date: date
    start_utc: datetime
    end_utc: datetime
    available_at: datetime
    wick_high: Decimal
    wick_low: Decimal
    body_high: Decimal
    body_low: Decimal
    bar_count: int


@dataclass(frozen=True, slots=True)
class RaidFact:
    side: str
    level: Decimal
    extreme_price: Decimal
    event_time: datetime
    available_at: datetime
    close_back_inside: bool


def _timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() != timezone.utc.utcoffset(parsed):
        raise ValueError("input timestamps must use UTC")
    return parsed


def load_bars(path: Path = DATA_PATH) -> tuple[MinuteBar, ...]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        rows = csv.DictReader(handle)
        return tuple(
            MinuteBar(
                event_time=_timestamp(row["timestamp"]),
                available_at=_timestamp(row["available_at"]),
                open=Decimal(row["open"]),
                high=Decimal(row["high"]),
                low=Decimal(row["low"]),
                close=Decimal(row["close"]),
                volume=Decimal(row["volume"]),
            )
            for row in rows
        )


def build_session_range(
    bars: Iterable[MinuteBar],
    local_date: date,
    session: dict[str, Any],
    *,
    evaluated_at: datetime,
    bar_index: Mapping[datetime, MinuteBar] | None = None,
) -> SessionRange | None:
    start_utc, end_utc = session_bounds_utc(local_date, session)
    if evaluated_at < end_utc:
        return None
    expected_count = int((end_utc - start_utc).total_seconds() // 60)
    expected_times = tuple(
        datetime.fromtimestamp(start_utc.timestamp() + 60 * index, timezone.utc)
        for index in range(expected_count)
    )
    if bar_index is None:
        selected = tuple(bar for bar in bars if start_utc <= bar.event_time < end_utc)
        if len(selected) != expected_count:
            return None
        selected_by_time = {bar.event_time: bar for bar in selected}
    else:
        selected_by_time = bar_index
    try:
        selected = tuple(selected_by_time[event_time] for event_time in expected_times)
    except KeyError:
        return None
    available_at = max(end_utc, max(bar.available_at for bar in selected))
    if evaluated_at < available_at:
        return None
    return SessionRange(
        interpretation_id=session["interpretation_id"],
        local_date=local_date,
        start_utc=start_utc,
        end_utc=end_utc,
        available_at=available_at,
        wick_high=max(bar.high for bar in selected),
        wick_low=min(bar.low for bar in selected),
        body_high=max(max(bar.open, bar.close) for bar in selected),
        body_low=min(min(bar.open, bar.close) for bar in selected),
        bar_count=len(selected),
    )


def first_raids(
    bars: Iterable[MinuteBar],
    session_range: SessionRange,
    *,
    observation_end_utc: datetime,
    evaluated_at: datetime,
    bar_index: Mapping[datetime, MinuteBar] | None = None,
) -> tuple[RaidFact, ...]:
    high_raid = None
    low_raid = None
    if bar_index is None:
        candidates = bars
    else:
        count = int((observation_end_utc - session_range.end_utc).total_seconds() // 60)
        candidates = (
            bar_index.get(session_range.end_utc + timedelta(minutes=index))
            for index in range(count)
        )
    for bar in candidates:
        if bar is None:
            continue
        if not (session_range.end_utc <= bar.event_time < observation_end_utc):
            continue
        if bar.available_at > evaluated_at:
            continue
        if high_raid is None and bar.high > session_range.wick_high:
            high_raid = RaidFact(
                side="HIGH",
                level=session_range.wick_high,
                extreme_price=bar.high,
                event_time=bar.event_time,
                available_at=bar.available_at,
                close_back_inside=bar.close <= session_range.wick_high,
            )
        if low_raid is None and bar.low < session_range.wick_low:
            low_raid = RaidFact(
                side="LOW",
                level=session_range.wick_low,
                extreme_price=bar.low,
                event_time=bar.event_time,
                available_at=bar.available_at,
                close_back_inside=bar.close >= session_range.wick_low,
            )
    return tuple(item for item in (high_raid, low_raid) if item is not None)


def _local_dates(bars: tuple[MinuteBar, ...], zone_name: str) -> tuple[date, ...]:
    zone = ZoneInfo(zone_name)
    return tuple(sorted({bar.event_time.astimezone(zone).date() for bar in bars}))


def _observation_end(local_date: date, session: dict[str, Any]) -> datetime:
    zone = ZoneInfo(session["timezone"])
    local_end = datetime.combine(
        local_date,
        time.fromisoformat(session["raid_observation_end_local"]),
        zone,
    )
    return local_end.astimezone(timezone.utc)


def _median_bps(widths: list[Decimal]) -> str | None:
    if not widths:
        return None
    return format(median(widths).quantize(Decimal("0.0001")), "f")


def annotate(
    bars: tuple[MinuteBar, ...],
    definitions: dict[str, Any],
    *,
    symbol: str | None = None,
    dataset_path: Path = DATA_PATH,
) -> dict[str, Any]:
    if not bars:
        raise ValueError("at least one bar is required")
    evaluated_at = max(bar.available_at for bar in bars)
    bar_index = {bar.event_time: bar for bar in bars}
    sessions = definitions["session_interpretations"]
    asia = next(
        item for item in sessions if item.get("selected_for_blind_annotation") is True
    )
    london_candidates = [item for item in sessions if item["role"] == "DR_IDR_WINDOW_CANDIDATE"]
    dates = _local_dates(bars, asia["timezone"])

    complete_asia: dict[date, SessionRange] = {}
    raid_facts: dict[date, tuple[RaidFact, ...]] = {}
    for local_date in dates:
        session_range = build_session_range(
            bars, local_date, asia, evaluated_at=evaluated_at, bar_index=bar_index
        )
        if session_range is None:
            continue
        complete_asia[local_date] = session_range
        raid_facts[local_date] = first_raids(
            bars,
            session_range,
            observation_end_utc=_observation_end(local_date, asia),
            evaluated_at=evaluated_at,
            bar_index=bar_index,
        )

    raid_classes = {"HIGH_ONLY": 0, "LOW_ONLY": 0, "DUAL": 0, "NO_RAID": 0}
    close_back_counts = {"HIGH": 0, "LOW": 0}
    for facts in raid_facts.values():
        sides = {fact.side for fact in facts}
        if sides == {"HIGH", "LOW"}:
            raid_classes["DUAL"] += 1
        elif sides == {"HIGH"}:
            raid_classes["HIGH_ONLY"] += 1
        elif sides == {"LOW"}:
            raid_classes["LOW_ONLY"] += 1
        else:
            raid_classes["NO_RAID"] += 1
        for fact in facts:
            close_back_counts[fact.side] += int(fact.close_back_inside)

    london_reports = []
    for candidate in london_candidates:
        ranges = []
        raid_available_by_close = 0
        widths_bps: list[Decimal] = []
        for local_date in dates:
            current = build_session_range(
                bars, local_date, candidate, evaluated_at=evaluated_at, bar_index=bar_index
            )
            if current is None:
                continue
            ranges.append(current)
            midpoint = (current.wick_high + current.wick_low) / Decimal("2")
            widths_bps.append(
                (current.wick_high - current.wick_low) / midpoint * Decimal("10000")
            )
            if any(
                fact.available_at <= current.available_at
                for fact in raid_facts.get(local_date, ())
            ):
                raid_available_by_close += 1
        london_reports.append(
            {
                "interpretation_id": candidate["interpretation_id"],
                "complete_ranges": len(ranges),
                "asia_raid_available_by_range_close": raid_available_by_close,
                "median_wick_width_bps": _median_bps(widths_bps),
                "selected": False,
            }
        )

    high_facts = sum((fact.side == "HIGH" for facts in raid_facts.values() for fact in facts))
    low_facts = sum((fact.side == "LOW" for facts in raid_facts.values() for fact in facts))
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "BLIND_BASE_EVENT_ANNOTATION_COMPLETE",
        "authority": "OFFLINE_OBSERVATION_ONLY",
        "dataset": {
            **({"symbol": symbol} if symbol is not None else {}),
            "path": str(dataset_path).replace("\\", "/"),
            "rows": len(bars),
            "first_event_time": bars[0].event_time.isoformat(),
            "last_event_time": bars[-1].event_time.isoformat(),
            "evaluated_at": evaluated_at.isoformat(),
        },
        "asia_hypothesis": {
            "interpretation_id": asia["interpretation_id"],
            "complete_ranges": len(complete_asia),
            "incomplete_or_boundary_dates": len(dates) - len(complete_asia),
            "first_high_raid_facts": high_facts,
            "first_low_raid_facts": low_facts,
            "raid_day_classes": raid_classes,
            "first_raid_close_back_inside": close_back_counts,
        },
        "london_interpretations": london_reports,
        "outcome_or_strategy_outputs_computed": False,
        "excluded_measurements": [
            "entries",
            "stops",
            "targets",
            "pnl",
            "future_returns",
            "mfe_mae",
            "variant_selection",
        ],
        "strategy_decisions_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
    }


def main() -> None:
    definitions = json.loads(DEFINITIONS_PATH.read_text(encoding="utf-8"))
    print(json.dumps(annotate(load_bars(), definitions), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
