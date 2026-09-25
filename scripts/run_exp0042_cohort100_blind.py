"""Run EXP-0042 over the frozen 100-symbol cohort without reading outcomes."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from cli.main import load_candles
from core.domain import FVGType, MarketTrend, SwingType
from data.aggregation import TimeframeAggregator
from engine.imbalance import FVGDetector
from engine.structure import StructureBreakDetector, SwingDetector
from scripts.exp0042_causal_semantics import (
    daily_thesis_invalidated,
    first_touch,
    next_h1_entry,
    owning_daily_break,
    redisplacement_confirmation,
    structural_invalidation,
)
from scripts.run_exp0040_blind_feasibility import annotate_symbol as annotate_exp0040
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


UTC = timezone.utc
DIRECTORY = Path("experiments/EXP-0042-d1-fvg-rebalance-charter")
CONTRACT_FILE = DIRECTORY / "cohort_100_blind_contract_v1.json"
TERMINAL = {
    "FULL_FIRST_TOUCH_INVALIDATED",
    "DAILY_THESIS_INVALIDATED",
    "DISTAL_EDGE_INVALIDATED",
    "EXPIRED_NO_REDISPLACEMENT",
    "DATA_UNAVAILABLE",
    "DESTINATION_UNAVAILABLE",
    "MISSED",
    "CONFIRMED",
}


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _contiguous_hourly(hourly) -> tuple[bool, int]:
    gaps = sum(
        current.event_time - previous.event_time != timedelta(hours=1)
        for previous, current in zip(hourly, hourly[1:])
    )
    return gaps == 0, gaps


def _distal_before_deadline(gap, touch, four_hour, as_of):
    deadline = min(touch.candle.available_at + timedelta(hours=24), as_of)
    for bar in four_hour:
        if not touch.candle.event_time <= bar.event_time or bar.available_at > deadline:
            continue
        if gap.fvg_type is FVGType.BULLISH and bar.low <= gap.bottom_price:
            return bar.available_at
        if gap.fvg_type is FVGType.BEARISH and bar.high >= gap.top_price:
            return bar.available_at
    return None


def _incumbent_overlap(direction, confirmation, h4_swings) -> bool:
    wanted = SwingType.SWING_LOW if direction is MarketTrend.BULLISH else SwingType.SWING_HIGH
    known = [
        item for item in h4_swings
        if item.swing_type is wanted and item.confirmed_at <= confirmation.event_time
    ]
    if not known:
        return False
    latest = max(known, key=lambda item: (item.bar_index, item.event_time, item.confirmed_at))
    if direction is MarketTrend.BULLISH:
        return confirmation.low < latest.price < confirmation.close
    return confirmation.high > latest.price > confirmation.close


def annotate_symbol(hourly, *, exp0040_semantics=None):
    aggregator = TimeframeAggregator()
    daily = aggregator.aggregate_candles(hourly, "1d")
    four_hour = aggregator.aggregate_candles(hourly, "4h")
    detector = SwingDetector(left_bars=2, right_bars=2)
    breaker = StructureBreakDetector()
    daily_swings = detector.detect_swings(daily)
    daily_breaks = breaker.detect_breaks(daily, daily_swings, resolve_overlaps=True)
    h4_swings = detector.detect_swings(four_hour)
    gaps = FVGDetector().detect_fvgs(daily)
    as_of = hourly[-1].available_at
    contiguous, missing_intervals = _contiguous_hourly(hourly)
    exp0040_times = set()
    if exp0040_semantics is not None:
        prior = annotate_exp0040(hourly, exp0040_semantics, include_trade_geometry=True)
        exp0040_times = {
            item["breakout_confirmed_at"]
            for item in prior["plans"]
            if item["lifecycle"] == "CONFIRMED"
        }

    funnel = Counter({"DAILY_FVG": len(gaps)})
    reasons = Counter()
    lifecycles = Counter()
    overlaps = Counter()
    facts = []
    if not contiguous:
        reasons["DATA_UNAVAILABLE_NONCONTIGUOUS_H1"] += len(gaps)
        return {
            "funnel": dict(funnel), "reasons": dict(reasons), "lifecycles": {},
            "overlaps": {}, "facts": [], "missing_intervals": missing_intervals,
            "window": {"start": hourly[0].event_time, "end": as_of},
        }

    for gap in gaps:
        owner = owning_daily_break(gap, daily_breaks)
        if owner is None:
            reasons["DAILY_FVG_LEG_OWNERSHIP_AMBIGUOUS"] += 1
            continue
        funnel["OWNED_SAME_DIRECTION_DAILY_FVG"] += 1
        touch = first_touch(gap, four_hour, as_of=as_of)
        if touch is None:
            lifecycles["UNTOUCHED_BY_WINDOW"] += 1
            continue
        funnel["FIRST_TOUCH"] += 1
        side = "BUY" if gap.fvg_type is FVGType.BULLISH else "SELL"
        base = {
            "symbol": gap.symbol,
            "side": side,
            "gap_created_at": gap.created_at,
            "first_touch_at": touch.candle.available_at,
        }
        if touch.depth == "FULL":
            lifecycles["FULL_FIRST_TOUCH_INVALIDATED"] += 1
            facts.append({**base, "terminal_at": touch.candle.available_at, "lifecycle": "FULL_FIRST_TOUCH_INVALIDATED"})
            continue
        funnel["FIRST_PARTIAL_TOUCH"] += 1
        if daily_thesis_invalidated(gap, owner, daily, daily_breaks, as_of=touch.candle.available_at):
            lifecycles["DAILY_THESIS_INVALIDATED"] += 1
            facts.append({**base, "terminal_at": touch.candle.available_at, "lifecycle": "DAILY_THESIS_INVALIDATED"})
            continue
        confirmation = redisplacement_confirmation(gap, touch, four_hour, h4_swings, as_of=as_of)
        if confirmation is None:
            distal_at = _distal_before_deadline(gap, touch, four_hour, as_of)
            if distal_at is not None:
                lifecycle, terminal_at = "DISTAL_EDGE_INVALIDATED", distal_at
            elif as_of >= touch.candle.available_at + timedelta(hours=24):
                lifecycle, terminal_at = "EXPIRED_NO_REDISPLACEMENT", touch.candle.available_at + timedelta(hours=24)
            else:
                lifecycle, terminal_at = "PENDING_REDISPLACEMENT", as_of
            lifecycles[lifecycle] += 1
            facts.append({**base, "terminal_at": terminal_at, "lifecycle": lifecycle})
            continue
        funnel["FOUR_HOUR_REDISPLACEMENT"] += 1
        if daily_thesis_invalidated(gap, owner, daily, daily_breaks, as_of=confirmation.available_at):
            lifecycles["DAILY_THESIS_INVALIDATED"] += 1
            facts.append({**base, "terminal_at": confirmation.available_at, "lifecycle": "DAILY_THESIS_INVALIDATED"})
            continue
        invalidation = structural_invalidation(gap, touch, confirmation, four_hour)
        entry = next_h1_entry(
            gap, confirmation, invalidation, daily_swings, hourly, as_of=as_of
        )
        base["confirmation_at"] = confirmation.available_at
        if entry is None:
            has_next = any(
                bar.event_time == confirmation.available_at
                and bar.available_at == confirmation.available_at + timedelta(hours=1)
                for bar in hourly
            )
            lifecycle = "DESTINATION_UNAVAILABLE" if has_next else "DATA_UNAVAILABLE"
            terminal_at = confirmation.available_at + timedelta(hours=1) if has_next else confirmation.available_at
            lifecycles[lifecycle] += 1
            facts.append({**base, "terminal_at": terminal_at, "lifecycle": lifecycle})
            continue
        lifecycle = "CONFIRMED" if entry.lifecycle == "EXECUTABLE_REFERENCE" else "MISSED"
        funnel["NEXT_H1_ENTRY_REFERENCE"] += 1
        lifecycles[lifecycle] += 1
        tags = []
        if _incumbent_overlap(owner.direction, confirmation, h4_swings):
            tags.append("INCUMBENT_SWEEP_RECLAIM_SAME_BAR")
        if confirmation.available_at in exp0040_times:
            tags.append("EXP0040_BREAKOUT_CONFIRMATION_SAME_BAR")
        for tag in tags:
            overlaps[tag] += 1
        facts.append({
            **base,
            "terminal_at": entry.candle.available_at,
            "lifecycle": lifecycle,
            "gross_rr": entry.gross_rr,
            "overlap_tags": tags,
        })
    funnel["CONFIRMED"] = lifecycles["CONFIRMED"]
    return {
        "funnel": dict(sorted(funnel.items())),
        "reasons": dict(sorted(reasons.items())),
        "lifecycles": dict(sorted(lifecycles.items())),
        "overlaps": dict(sorted(overlaps.items())),
        "facts": facts,
        "missing_intervals": missing_intervals,
        "window": {"start": hourly[0].event_time, "end": as_of},
    }


def _signature(facts, cutoff):
    return sorted(
        (
            item["gap_created_at"].isoformat(),
            item["terminal_at"].isoformat(),
            item["lifecycle"],
            item.get("confirmation_at").isoformat() if item.get("confirmation_at") else None,
        )
        for item in facts
        if item["lifecycle"] in TERMINAL and item["terminal_at"] <= cutoff
    )


def _concentration(items):
    by_symbol = Counter(item["symbol"] for item in items)
    by_side = Counter(item["side"] for item in items)
    total = len(items)
    return {
        "count": total,
        "symbol_count": len(by_symbol),
        "maximum_single_symbol_share": max(by_symbol.values(), default=0) / total if total else None,
        "by_symbol": dict(sorted(by_symbol.items())),
        "by_side": dict(sorted(by_side.items())),
    }


def run(root: Path):
    contract_path = root / CONTRACT_FILE
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    source_path = root / contract["source_manifest"]["path"]
    semantics_path = root / contract["causal_semantics"]["path"]
    if sha256(source_path) != contract["source_manifest"]["sha256"]:
        raise ValueError("source manifest hash mismatch")
    if sha256(semantics_path) != contract["causal_semantics"]["sha256"]:
        raise ValueError("causal semantics hash mismatch")
    source = json.loads(source_path.read_text(encoding="utf-8"))
    ordered = source["selection"]["symbols_in_registration_rank_order"]
    development = {symbol for rank, symbol in enumerate(ordered, 1) if rank % 5 != 0}
    held_out = set(ordered) - development
    exp0040_pin = contract["overlap_source_pins"]["exp0040_causal_semantics"]
    exp0040_path = root / exp0040_pin["path"]
    if sha256(exp0040_path) != exp0040_pin["sha256"]:
        raise ValueError("EXP-0040 overlap semantics hash mismatch")
    exp0040_semantics = json.loads(exp0040_path.read_text(encoding="utf-8"))
    aggregate_funnel, aggregate_reasons = Counter(), Counter()
    aggregate_lifecycles, aggregate_overlaps = Counter(), Counter()
    rows, all_facts, prefix_checks = [], [], []
    starts, ends = [], []
    datasets = {}
    prefix_symbols = set(contract["prefix_audit"]["symbols"])
    fractions = [float(item) for item in contract["prefix_audit"]["cutoff_fractions"]]

    for index, symbol in enumerate(ordered, 1):
        dataset = source["datasets"][symbol]
        path = root / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash mismatch: {symbol}")
        datasets[symbol] = dataset["sha256"]
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        result = annotate_symbol(hourly, exp0040_semantics=exp0040_semantics)
        aggregate_funnel.update(result["funnel"])
        aggregate_reasons.update(result["reasons"])
        aggregate_lifecycles.update(result["lifecycles"])
        aggregate_overlaps.update(result["overlaps"])
        all_facts.extend(result["facts"])
        starts.append(result["window"]["start"])
        ends.append(result["window"]["end"])
        rows.append({
            "rank": index, "symbol": symbol,
            "partition": "DEVELOPMENT" if symbol in development else "HELD_OUT",
            "daily_fvgs": result["funnel"].get("DAILY_FVG", 0),
            "partial_first_touches": result["funnel"].get("FIRST_PARTIAL_TOUCH", 0),
            "confirmations": result["lifecycles"].get("CONFIRMED", 0),
            "missing_intervals": result["missing_intervals"],
        })
        if symbol in prefix_symbols:
            for fraction in fractions:
                length = max(1, int(len(hourly) * fraction))
                prefix = hourly[:length]
                prefix_result = annotate_symbol(prefix, exp0040_semantics=None)
                cutoff = prefix[-1].available_at
                expected = _signature(result["facts"], cutoff)
                actual = _signature(prefix_result["facts"], cutoff)
                prefix_checks.append({
                    "symbol": symbol, "fraction": fraction,
                    "cutoff": cutoff.isoformat(), "exact_match": actual == expected,
                    "prefix_terminal_facts": len(actual), "full_terminal_facts": len(expected),
                })
        print(f"[{index:03d}/100] {symbol} confirmed={rows[-1]['confirmations']}", flush=True)

    dev_start = _time(contract["count_windows"]["development_oos_start_utc"])
    held_start = _time(contract["count_windows"]["held_out_start_utc"])
    end = _time(contract["count_windows"]["entry_end_utc_exclusive"])
    confirmed = [item for item in all_facts if item["lifecycle"] == "CONFIRMED"]
    dev = [item for item in confirmed if item["symbol"] in development and dev_start <= item["terminal_at"] < end]
    held = [item for item in confirmed if item["symbol"] in held_out and held_start <= item["terminal_at"] < end]
    dev_concentration, held_concentration = _concentration(dev), _concentration(held)
    gates = contract["sample_gates_for_later_protocol"]
    checks = {
        "development_count": len(dev) >= gates["development_confirmations_gte"],
        "development_symbols": dev_concentration["symbol_count"] >= gates["development_symbol_count_gte"],
        "development_concentration": dev_concentration["maximum_single_symbol_share"] is not None and dev_concentration["maximum_single_symbol_share"] <= float(gates["development_max_single_symbol_share_lte"]),
        "held_out_count": len(held) >= gates["held_out_confirmations_gte"],
        "held_out_symbols": held_concentration["symbol_count"] >= gates["held_out_symbol_count_gte"],
        "held_out_concentration": held_concentration["maximum_single_symbol_share"] is not None and held_concentration["maximum_single_symbol_share"] <= float(gates["held_out_max_single_symbol_share_lte"]),
        "prefix_invariance": all(item["exact_match"] for item in prefix_checks),
        "no_missing_hourly_intervals": sum(item["missing_intervals"] for item in rows) == 0,
    }
    timestamps = sorted({item["confirmation_at"] for item in confirmed})
    intervals = [(b - a).total_seconds() / 3600 for a, b in zip(timestamps, timestamps[1:])]
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0042",
        "status": "BLIND_FEASIBILITY_PASSED" if all(checks.values()) else "BLIND_FEASIBILITY_BLOCKED",
        "generated_at": datetime.now(UTC).isoformat(),
        "counts_only": True,
        "outcomes_accessed": False,
        "common_window": {"start": max(starts).isoformat(), "end": min(ends).isoformat()},
        "aggregate": {
            "funnel": dict(sorted(aggregate_funnel.items())),
            "reasons": dict(sorted(aggregate_reasons.items())),
            "lifecycles": dict(sorted(aggregate_lifecycles.items())),
            "distinct_confirmation_timestamps": len(timestamps),
            "median_interarrival_hours": median(intervals) if intervals else None,
            "maximum_drought_hours": max(intervals, default=None),
            "overlaps": dict(sorted(aggregate_overlaps.items())),
        },
        "sample_preflight": {
            "development": dev_concentration,
            "held_out": held_concentration,
            "checks": checks,
        },
        "prefix_audit": prefix_checks,
        "overlap_coverage": {
            "incumbent": "100_SYMBOL_CAUSAL_SAME_BAR_PREDICATE",
            "exp0040": "100_SYMBOL_FROZEN_BLIND_ANNOTATOR",
            "exp0038": "NOT_EVENT_LEVEL_COMPARABLE_AGGREGATE_ONLY_10_SYMBOL_1M_REPORT",
            "eligibility_changed_by_tag": False,
        },
        "symbols": rows,
        "input_hashes": {
            "contract": sha256(contract_path),
            "source_manifest": sha256(source_path),
            "causal_semantics": sha256(semantics_path),
            "exp0040_causal_semantics": sha256(exp0040_path),
            "runner": sha256(Path(__file__)),
            "datasets": datasets,
        },
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
        },
        "authority": {"outcome_replay": False, "runtime_change": False, "live_orders": False},
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    payload = run(root)
    output = root / DIRECTORY / "cohort_100_blind_report_v1.json"
    output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": payload["status"], "aggregate": payload["aggregate"], "sample_preflight": payload["sample_preflight"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
