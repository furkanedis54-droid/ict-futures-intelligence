"""Run EXP-0044 over the frozen cohort without reading trade outcomes."""

from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from math import ceil
from pathlib import Path
from statistics import median

from cli.main import load_candles
from core.domain import FVGType, MarketTrend, SwingType
from data.aggregation import TimeframeAggregator
from engine.imbalance import FVGDetector
from engine.structure import StructureBreakDetector, SwingDetector
from scripts.exp0044_causal_semantics import (
    ENTRY_WINDOW,
    REVERSAL_WINDOW,
    assess_h1_entry,
    first_daily_level_raid,
    latest_daily_direction,
    owned_h1_fvg,
    reversal_confirmation,
)
from scripts.run_exp0040_blind_feasibility import annotate_symbol as annotate_exp0040
from scripts.run_exp0042_cohort100_blind import annotate_symbol as annotate_exp0042
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


UTC = timezone.utc
DIRECTORY = Path("experiments/EXP-0044-d1-external-liquidity-reversal-charter")
CONTRACT_FILE = DIRECTORY / "cohort_100_blind_contract_v1.json"
REPORT_FILE = DIRECTORY / "cohort_100_blind_report_v1.json"
TERMINAL_LIFECYCLES = {
    "DAILY_DIRECTION_UNAVAILABLE",
    "DAILY_DIRECTION_MISMATCH",
    "FOUR_HOUR_CLOSE_AT_LEVEL_AMBIGUOUS",
    "FOUR_HOUR_ACCEPTANCE_NOT_REVERSAL",
    "FOUR_HOUR_ANCHOR_UNAVAILABLE",
    "DAILY_DIRECTION_CHANGED_BEFORE_CONFIRMATION",
    "RAID_EXTREME_INVALIDATED_BEFORE_CONFIRMATION",
    "FOUR_HOUR_REVERSAL_BREAK_ABSENT",
    "H1_FVG_OWNERSHIP_UNAVAILABLE",
    "DATA_UNAVAILABLE",
    "DAILY_DIRECTION_CHANGED_BEFORE_ENTRY",
    "RAID_EXTREME_INVALIDATED",
    "H1_FVG_FULLY_MITIGATED",
    "OPPOSING_DAILY_DESTINATION_UNAVAILABLE",
    "CONFIRMATION_GEOMETRY_INVALID",
    "INSUFFICIENT_NET_TARGET_ROOM",
    "TOUCHED_WITHOUT_REJECTION",
    "THESIS_EXPIRED",
    "ENTRY_CONFIRMED",
}


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _contiguous_hourly(hourly) -> tuple[bool, int]:
    gaps = sum(
        current.event_time - previous.event_time != timedelta(hours=1)
        for previous, current in zip(hourly, hourly[1:])
    )
    return gaps == 0, gaps


def _reversal_failure(raid, four_hour, h4_swings, daily_breaks, as_of):
    wanted = (
        SwingType.SWING_HIGH
        if raid.reversal_direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    anchors = [
        item
        for item in h4_swings
        if item.swing_type is wanted
        and item.event_time < raid.candle.event_time
        and item.confirmed_at <= raid.candle.event_time
    ]
    if not anchors:
        return "FOUR_HOUR_ANCHOR_UNAVAILABLE", raid.candle.available_at
    deadline = raid.candle.available_at + REVERSAL_WINDOW
    candidates = sorted(
        (
            bar
            for bar in four_hour
            if bar.event_time >= raid.candle.available_at
            and bar.available_at <= min(as_of, deadline)
        ),
        key=lambda item: (item.available_at, item.event_time),
    )
    for bar in candidates:
        direction = latest_daily_direction(
            daily_breaks, symbol=raid.level.symbol, as_of=bar.available_at
        )
        if direction is not raid.original_direction:
            return "DAILY_DIRECTION_CHANGED_BEFORE_CONFIRMATION", bar.available_at
        breached = (
            bar.low < raid.extreme
            if raid.reversal_direction is MarketTrend.BULLISH
            else bar.high > raid.extreme
        )
        if breached:
            return "RAID_EXTREME_INVALIDATED_BEFORE_CONFIRMATION", bar.available_at
    if as_of >= deadline:
        return "FOUR_HOUR_REVERSAL_BREAK_ABSENT", deadline
    return "PENDING_FOUR_HOUR_REVERSAL", as_of


def _incumbent_overlap(direction, confirmation, h4_swings) -> bool:
    wanted = (
        SwingType.SWING_LOW
        if direction is MarketTrend.BULLISH
        else SwingType.SWING_HIGH
    )
    known = [
        item
        for item in h4_swings
        if item.swing_type is wanted and item.confirmed_at <= confirmation.event_time
    ]
    if not known:
        return False
    latest = max(
        known,
        key=lambda item: (item.bar_index, item.event_time, item.confirmed_at),
    )
    if direction is MarketTrend.BULLISH:
        return confirmation.low < latest.price < confirmation.close
    return confirmation.high > latest.price > confirmation.close


def _terminal_signature(facts, cutoff):
    return sorted(
        (
            item["level_event_time"].isoformat(),
            item["raid_at"].isoformat(),
            item["terminal_at"].isoformat(),
            item["lifecycle"],
            item.get("confirmation_at").isoformat()
            if item.get("confirmation_at")
            else None,
        )
        for item in facts
        if item["lifecycle"] in TERMINAL_LIFECYCLES
        and item["terminal_at"] <= cutoff
    )


def _distribution(values):
    ordered = sorted(float(item) for item in values)
    if not ordered:
        return {"count": 0, "minimum": None, "median": None, "p90": None, "maximum": None}
    return {
        "count": len(ordered),
        "minimum": ordered[0],
        "median": median(ordered),
        "p90": ordered[max(0, ceil(0.90 * len(ordered)) - 1)],
        "maximum": ordered[-1],
    }


def _concentration(items):
    by_symbol = Counter(item["symbol"] for item in items)
    by_side = Counter(item["side"] for item in items)
    total = len(items)
    return {
        "count": total,
        "symbol_count": len(by_symbol),
        "maximum_single_symbol_share": (
            max(by_symbol.values(), default=0) / total if total else None
        ),
        "by_symbol": dict(sorted(by_symbol.items())),
        "by_side": dict(sorted(by_side.items())),
    }


def annotate_symbol(hourly, exp0040_semantics):
    aggregator = TimeframeAggregator()
    daily = aggregator.aggregate_candles(hourly, "1d")
    four_hour = aggregator.aggregate_candles(hourly, "4h")
    swing_detector = SwingDetector(left_bars=2, right_bars=2)
    break_detector = StructureBreakDetector()
    daily_swings = swing_detector.detect_swings(daily)
    daily_breaks = break_detector.detect_breaks(
        daily, daily_swings, resolve_overlaps=True
    )
    h4_swings = swing_detector.detect_swings(four_hour)
    h1_gaps = FVGDetector().detect_fvgs(hourly)
    as_of = hourly[-1].available_at
    contiguous, missing_intervals = _contiguous_hourly(hourly)

    exp0040 = annotate_exp0040(
        hourly, exp0040_semantics, include_trade_geometry=True
    )
    exp0040_times = {
        item["breakout_confirmed_at"]
        for item in exp0040["plans"]
        if item["lifecycle"] == "CONFIRMED"
    }
    exp0042 = annotate_exp0042(hourly, exp0040_semantics=None)
    exp0042_times = {
        item["confirmation_at"]
        for item in exp0042["facts"]
        if item["lifecycle"] == "CONFIRMED" and item.get("confirmation_at")
    }

    funnel = Counter({"RAW_DAILY_LEVELS": len(daily_swings)})
    lifecycles = Counter()
    reasons = Counter()
    overlaps = Counter()
    facts = []
    geometry = []
    if not contiguous:
        reasons["DATA_UNAVAILABLE_NONCONTIGUOUS_H1"] += len(daily_swings)
        return {
            "funnel": dict(funnel),
            "lifecycles": {},
            "reasons": dict(reasons),
            "overlaps": {},
            "facts": [],
            "geometry": [],
            "missing_intervals": missing_intervals,
            "window": {"start": hourly[0].event_time, "end": as_of},
        }

    for level in daily_swings:
        original_direction = (
            MarketTrend.BULLISH
            if level.swing_type is SwingType.SWING_HIGH
            else MarketTrend.BEARISH
        )
        raid = first_daily_level_raid(
            level, original_direction, four_hour, as_of=as_of
        )
        if raid is None:
            lifecycles["UNRAIDED_BY_WINDOW"] += 1
            continue
        funnel["FIRST_RAIDS"] += 1
        base = {
            "symbol": level.symbol,
            "side": "BUY"
            if raid.reversal_direction is MarketTrend.BULLISH
            else "SELL",
            "level_event_time": level.event_time,
            "level_confirmed_at": level.confirmed_at,
            "raid_at": raid.candle.available_at,
        }
        direction = latest_daily_direction(
            daily_breaks, symbol=level.symbol, as_of=raid.candle.event_time
        )
        if direction is None:
            lifecycle = "DAILY_DIRECTION_UNAVAILABLE"
            lifecycles[lifecycle] += 1
            facts.append({**base, "terminal_at": raid.candle.available_at, "lifecycle": lifecycle})
            continue
        if direction is not original_direction:
            lifecycle = "DAILY_DIRECTION_MISMATCH"
            lifecycles[lifecycle] += 1
            facts.append({**base, "terminal_at": raid.candle.available_at, "lifecycle": lifecycle})
            continue
        funnel["DIRECTION_OWNED_FIRST_RAIDS"] += 1
        if raid.disposition != "RECLAIM":
            lifecycle = (
                "FOUR_HOUR_CLOSE_AT_LEVEL_AMBIGUOUS"
                if raid.disposition == "CLOSE_AT_LEVEL_AMBIGUOUS"
                else "FOUR_HOUR_ACCEPTANCE_NOT_REVERSAL"
            )
            lifecycles[lifecycle] += 1
            facts.append({**base, "terminal_at": raid.candle.available_at, "lifecycle": lifecycle})
            continue
        funnel["FOUR_HOUR_RECLAIMS"] += 1
        confirmation = reversal_confirmation(
            raid, four_hour, h4_swings, daily_breaks, as_of=as_of
        )
        if confirmation is None:
            lifecycle, terminal_at = _reversal_failure(
                raid, four_hour, h4_swings, daily_breaks, as_of
            )
            lifecycles[lifecycle] += 1
            facts.append({**base, "terminal_at": terminal_at, "lifecycle": lifecycle})
            continue
        funnel["FOUR_HOUR_REVERSAL_CONFIRMATIONS"] += 1
        base["confirmation_at"] = confirmation.candle.available_at
        gap = owned_h1_fvg(confirmation, h1_gaps)
        if gap is None:
            lifecycle = "H1_FVG_OWNERSHIP_UNAVAILABLE"
            lifecycles[lifecycle] += 1
            facts.append({**base, "terminal_at": confirmation.candle.available_at, "lifecycle": lifecycle})
            continue
        funnel["OWNED_H1_FVGS"] += 1
        entry = assess_h1_entry(
            confirmation,
            gap,
            hourly,
            daily_swings,
            daily_breaks,
            as_of=as_of,
        )
        lifecycle = entry.reason
        lifecycles[lifecycle] += 1
        if entry.rejection_candle is not None:
            funnel["H1_ENTRY_CONFIRMATIONS"] += 1
        tags = []
        confirm_at = confirmation.candle.available_at
        if _incumbent_overlap(
            raid.reversal_direction, confirmation.candle, h4_swings
        ):
            tags.append("INCUMBENT_SWEEP_RECLAIM_SAME_BAR")
        if confirm_at in exp0040_times:
            tags.append("EXP0040_BREAKOUT_CONFIRMATION_SAME_BAR")
        if confirm_at in exp0042_times:
            tags.append("EXP0042_REDISPLACEMENT_CONFIRMATION_SAME_BAR")
        for tag in tags:
            overlaps[tag] += 1
        fact = {
            **base,
            "terminal_at": entry.decision_at,
            "lifecycle": lifecycle,
            "overlap_tags": tags,
        }
        if entry.raw_rr is not None:
            funnel["STRUCTURALLY_VALID_PLANS"] += 1
            risk_bps = abs(entry.entry - entry.invalidation) / entry.entry * 10_000
            room_bps = abs(entry.destination - entry.entry) / entry.entry * 10_000
            gap_bps = (
                abs(entry.entry - confirmation.candle.close)
                / confirmation.candle.close
                * 10_000
            )
            row = {
                "symbol": level.symbol,
                "side": base["side"],
                "terminal_at": entry.decision_at,
                "raw_rr": entry.raw_rr,
                "live_rr": entry.live_rr,
                "structural_risk_bps": risk_bps,
                "destination_room_bps": room_bps,
                "confirmation_to_entry_gap_bps": gap_bps,
            }
            geometry.append(row)
            fact.update(row)
        if lifecycle == "ENTRY_CONFIRMED":
            funnel["POST_SLIPPAGE_RR_ELIGIBLE_PLANS"] += 1
        facts.append(fact)
    return {
        "funnel": dict(sorted(funnel.items())),
        "lifecycles": dict(sorted(lifecycles.items())),
        "reasons": dict(sorted(reasons.items())),
        "overlaps": dict(sorted(overlaps.items())),
        "facts": facts,
        "geometry": geometry,
        "missing_intervals": missing_intervals,
        "window": {"start": hourly[0].event_time, "end": as_of},
    }


def run(root: Path):
    contract_path = root / CONTRACT_FILE
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    source_path = root / contract["source_manifest"]["path"]
    semantics_path = root / contract["causal_semantics"]["path"]
    if sha256(source_path) != contract["source_manifest"]["sha256"]:
        raise ValueError("source manifest hash mismatch")
    if sha256(semantics_path) != contract["causal_semantics"]["sha256"]:
        raise ValueError("EXP-0044 causal semantics hash mismatch")
    for pin in contract["overlap_source_pins"].values():
        if sha256(root / pin["path"]) != pin["sha256"]:
            raise ValueError(f"overlap source hash mismatch: {pin['path']}")
    source = json.loads(source_path.read_text(encoding="utf-8"))
    exp0040_path = root / contract["overlap_source_pins"]["exp0040_causal_semantics"]["path"]
    exp0040_semantics = json.loads(exp0040_path.read_text(encoding="utf-8"))
    ordered = source["selection"]["symbols_in_registration_rank_order"]
    development = {symbol for rank, symbol in enumerate(ordered, 1) if rank % 5 != 0}
    held_out = set(ordered) - development
    aggregate_funnel = Counter()
    aggregate_lifecycles = Counter()
    aggregate_reasons = Counter()
    aggregate_overlaps = Counter()
    rows, all_facts, all_geometry, prefix_checks = [], [], [], []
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
        result = annotate_symbol(hourly, exp0040_semantics)
        aggregate_funnel.update(result["funnel"])
        aggregate_lifecycles.update(result["lifecycles"])
        aggregate_reasons.update(result["reasons"])
        aggregate_overlaps.update(result["overlaps"])
        all_facts.extend(result["facts"])
        all_geometry.extend(result["geometry"])
        starts.append(result["window"]["start"])
        ends.append(result["window"]["end"])
        eligible = sum(item["lifecycle"] == "ENTRY_CONFIRMED" for item in result["facts"])
        rows.append({
            "rank": index,
            "symbol": symbol,
            "partition": "DEVELOPMENT" if symbol in development else "HELD_OUT",
            "raw_daily_levels": result["funnel"].get("RAW_DAILY_LEVELS", 0),
            "four_hour_reclaims": result["funnel"].get("FOUR_HOUR_RECLAIMS", 0),
            "h1_entry_confirmations": result["funnel"].get("H1_ENTRY_CONFIRMATIONS", 0),
            "post_slippage_rr_eligible_plans": eligible,
            "missing_intervals": result["missing_intervals"],
        })
        if symbol in prefix_symbols:
            for fraction in fractions:
                length = max(1, int(len(hourly) * fraction))
                prefix = hourly[:length]
                prefix_result = annotate_symbol(prefix, exp0040_semantics)
                cutoff = prefix[-1].available_at
                expected = _terminal_signature(result["facts"], cutoff)
                actual = _terminal_signature(prefix_result["facts"], cutoff)
                prefix_checks.append({
                    "symbol": symbol,
                    "fraction": fraction,
                    "cutoff": cutoff.isoformat(),
                    "exact_match": actual == expected,
                    "prefix_terminal_facts": len(actual),
                    "full_terminal_facts": len(expected),
                })
        print(
            f"[{index:03d}/100] {symbol} eligible={eligible}", flush=True
        )

    dev_start = _time(contract["count_windows"]["development_oos_start_utc"])
    held_start = _time(contract["count_windows"]["held_out_start_utc"])
    end = _time(contract["count_windows"]["entry_end_utc_exclusive"])
    eligible = [item for item in all_facts if item["lifecycle"] == "ENTRY_CONFIRMED"]
    dev = [
        item for item in eligible
        if item["symbol"] in development and dev_start <= item["terminal_at"] < end
    ]
    held = [
        item for item in eligible
        if item["symbol"] in held_out and held_start <= item["terminal_at"] < end
    ]
    dev_concentration = _concentration(dev)
    held_concentration = _concentration(held)
    gates = contract["sample_gates_for_later_protocol"]
    checks = {
        "development_count": len(dev) >= gates["development_post_slippage_rr_eligible_plans_gte"],
        "development_symbols": dev_concentration["symbol_count"] >= gates["development_symbol_count_gte"],
        "development_concentration": dev_concentration["maximum_single_symbol_share"] is not None and dev_concentration["maximum_single_symbol_share"] <= float(gates["development_max_single_symbol_share_lte"]),
        "held_out_count": len(held) >= gates["held_out_post_slippage_rr_eligible_plans_gte"],
        "held_out_symbols": held_concentration["symbol_count"] >= gates["held_out_symbol_count_gte"],
        "held_out_concentration": held_concentration["maximum_single_symbol_share"] is not None and held_concentration["maximum_single_symbol_share"] <= float(gates["held_out_max_single_symbol_share_lte"]),
        "prefix_invariance": len(prefix_checks) == 6 and all(item["exact_match"] for item in prefix_checks),
        "no_missing_hourly_intervals": sum(item["missing_intervals"] for item in rows) == 0,
    }
    timestamps = sorted({item["terminal_at"] for item in eligible})
    intervals = [
        (current - prior).total_seconds() / 3600
        for prior, current in zip(timestamps, timestamps[1:])
    ]
    geometry = {
        "raw_rr": _distribution(item["raw_rr"] for item in all_geometry),
        "post_slippage_live_rr": _distribution(item["live_rr"] for item in all_geometry),
        "structural_risk_bps": _distribution(item["structural_risk_bps"] for item in all_geometry),
        "destination_room_bps": _distribution(item["destination_room_bps"] for item in all_geometry),
        "confirmation_to_entry_gap_bps": _distribution(item["confirmation_to_entry_gap_bps"] for item in all_geometry),
    }
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0044",
        "status": "BLIND_FEASIBILITY_PASSED" if all(checks.values()) else "BLIND_FEASIBILITY_BLOCKED",
        "generated_at": datetime.now(UTC).isoformat(),
        "counts_and_geometry_only": True,
        "outcomes_accessed": False,
        "common_window": {"start": max(starts).isoformat(), "end": min(ends).isoformat()},
        "aggregate": {
            "funnel": dict(sorted(aggregate_funnel.items())),
            "lifecycles": dict(sorted(aggregate_lifecycles.items())),
            "reasons": dict(sorted(aggregate_reasons.items())),
            "geometry": geometry,
            "distinct_eligible_plan_timestamps": len(timestamps),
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
            "exp0042": "100_SYMBOL_FROZEN_BLIND_ANNOTATOR",
            "exp0038": "NOT_EVENT_LEVEL_COMPARABLE_OUTSIDE_10_SYMBOL_1M_COHORT",
            "eligibility_changed_by_tag": False,
        },
        "symbols": rows,
        "input_hashes": {
            "contract": sha256(contract_path),
            "source_manifest": sha256(source_path),
            "causal_semantics": sha256(semantics_path),
            "runner": sha256(Path(__file__)),
            "overlap_sources": {
                name: sha256(root / pin["path"])
                for name, pin in contract["overlap_source_pins"].items()
            },
            "datasets": datasets,
        },
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
        },
        "authority": {
            "outcome_replay": False,
            "runtime_change": False,
            "live_orders": False,
        },
    }


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    output = root / REPORT_FILE
    if output.exists():
        raise FileExistsError(f"blind report is write-once: {output}")
    payload = run(root)
    output.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps({
        "status": payload["status"],
        "aggregate": payload["aggregate"],
        "sample_preflight": payload["sample_preflight"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
