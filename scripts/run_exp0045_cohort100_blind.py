"""Run EXP-0045 over the frozen cohort without reading trade outcomes."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from math import ceil
from pathlib import Path
from statistics import median

from cli.main import load_candles
from core.domain import FVGType, MarketTrend, SwingType
from data.aggregation import TimeframeAggregator
from engine.imbalance import FVGDetector
from engine.structure import StructureBreakDetector, SwingDetector
from scripts.exp0045_causal_semantics import (
    assess_h1_entry,
    candidate_key,
    causal_daily_dealing_range,
    confirm_internal_displacement,
    fvg_in_correct_value_half,
    latest_daily_direction,
    owned_four_hour_fvg,
)
from scripts.run_exp0040_blind_feasibility import annotate_symbol as annotate_exp0040
from scripts.run_exp0042_cohort100_blind import annotate_symbol as annotate_exp0042
from scripts.run_exp0044_cohort100_blind import annotate_symbol as annotate_exp0044
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


UTC = timezone.utc
DIRECTORY = Path("experiments/EXP-0045-d1-dealing-range-value-repricing-charter")
CONTRACT_FILE = DIRECTORY / "cohort_100_blind_contract_v1.json"
REPORT_FILE = DIRECTORY / "cohort_100_blind_report_v1.json"
STAGES = (
    "4H_BARS_WITH_DAILY_DIRECTION",
    "4H_BARS_WITH_CAUSAL_DAILY_RANGE",
    "INTERNAL_4H_DISPLACEMENTS",
    "IMPULSE_OWNED_DIRECTIONAL_4H_FVGS",
    "VALUE_LOCATED_OWNED_4H_FVGS",
    "FIRST_PARTIAL_REPRICINGS",
    "H1_REJECTION_CONFIRMATIONS",
    "STRUCTURALLY_VALID_PLANS",
    "POST_SLIPPAGE_RR_ELIGIBLE_PLANS",
)
NONTERMINAL = {"PENDING_FVG_AVAILABILITY", "PENDING_FIRST_REPRICING"}


def _time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _contiguous_hourly(hourly) -> tuple[bool, int]:
    gaps = sum(
        current.event_time - previous.event_time != timedelta(hours=1)
        for previous, current in zip(hourly, hourly[1:])
    )
    return gaps == 0, gaps


def _distribution(values):
    ordered = sorted(float(item) for item in values)
    if not ordered:
        return {
            "count": 0,
            "minimum": None,
            "median": None,
            "p90": None,
            "maximum": None,
        }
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
    by_timestamp = Counter(item["terminal_at"] for item in items)
    total = len(items)
    return {
        "count": total,
        "symbol_count": len(by_symbol),
        "maximum_single_symbol_share": (
            max(by_symbol.values(), default=0) / total if total else None
        ),
        "maximum_same_timestamp_share": (
            max(by_timestamp.values(), default=0) / total if total else None
        ),
        "maximum_same_timestamp_count": max(by_timestamp.values(), default=0),
        "by_symbol": dict(sorted(by_symbol.items())),
        "by_side": dict(sorted(by_side.items())),
    }


def _candidate_id(key: tuple) -> str:
    return "|".join(item.isoformat() if isinstance(item, datetime) else str(item) for item in key)


def _terminal_signature(facts, cutoff):
    return sorted(
        (
            item["candidate_id"],
            item["terminal_at"].isoformat(),
            item["lifecycle"],
        )
        for item in facts
        if item["lifecycle"] not in NONTERMINAL and item["terminal_at"] <= cutoff
    )


def _incumbent_overlap(direction, candle, h4_swings) -> bool:
    wanted = SwingType.SWING_LOW if direction is MarketTrend.BULLISH else SwingType.SWING_HIGH
    known = [
        item
        for item in h4_swings
        if item.swing_type is wanted and item.confirmed_at <= candle.event_time
    ]
    if not known:
        return False
    latest = max(known, key=lambda item: (item.bar_index, item.event_time, item.confirmed_at))
    if direction is MarketTrend.BULLISH:
        return candle.low < latest.price < candle.close
    return candle.high > latest.price > candle.close


def _control_bucket(gap, range_, direction):
    low = range_.low_swing.price
    high = range_.high_swing.price
    eq = range_.equilibrium_price
    if gap.bottom_price < low or gap.top_price > high:
        return "OUTSIDE_FROZEN_DAILY_RANGE"
    if gap.bottom_price < eq < gap.top_price:
        return "SPANS_DAILY_EQUILIBRIUM"
    opposite = (
        eq <= gap.bottom_price < gap.top_price <= high
        if direction is MarketTrend.BULLISH
        else low <= gap.bottom_price < gap.top_price <= eq
    )
    return "WHOLE_FVG_IN_WRONG_VALUE_HALF" if opposite else "VALUE_BOUNDARY_AMBIGUOUS"


def annotate_symbol(hourly, exp0040_semantics, *, include_overlaps=True):
    aggregator = TimeframeAggregator()
    daily = aggregator.aggregate_candles(hourly, "1d")
    four_hour = aggregator.aggregate_candles(hourly, "4h")
    swing_detector = SwingDetector(left_bars=2, right_bars=2)
    daily_swings = swing_detector.detect_swings(daily)
    daily_breaks = StructureBreakDetector().detect_breaks(
        daily, daily_swings, resolve_overlaps=True
    )
    h4_swings = swing_detector.detect_swings(four_hour)
    h4_gaps = FVGDetector().detect_fvgs(four_hour)
    gaps_by_created = defaultdict(list)
    for gap in h4_gaps:
        gaps_by_created[gap.created_at].append(gap)
    as_of = hourly[-1].available_at
    contiguous, missing_intervals = _contiguous_hourly(hourly)

    exp0040_times, exp0042_times, exp0044_times = set(), set(), set()
    if include_overlaps and contiguous:
        prior_40 = annotate_exp0040(hourly, exp0040_semantics, include_trade_geometry=True)
        exp0040_times = {
            item["breakout_confirmed_at"]
            for item in prior_40["plans"]
            if item["lifecycle"] == "CONFIRMED"
        }
        prior_42 = annotate_exp0042(hourly, exp0040_semantics=None)
        exp0042_times = {
            item["confirmation_at"]
            for item in prior_42["facts"]
            if item["lifecycle"] == "CONFIRMED" and item.get("confirmation_at")
        }
        prior_44 = annotate_exp0044(hourly, exp0040_semantics)
        exp0044_times = {
            item["confirmation_at"]
            for item in prior_44["facts"]
            if item.get("confirmation_at")
        }

    funnel = Counter()
    lifecycles = Counter()
    reasons = Counter()
    overlaps = Counter()
    controls = Counter()
    facts = []
    geometry = []
    if not contiguous:
        reasons["DATA_UNAVAILABLE_NONCONTIGUOUS_H1"] += 1
        return {
            "funnel": {},
            "lifecycles": {},
            "reasons": dict(reasons),
            "overlaps": {},
            "controls": {},
            "facts": [],
            "geometry": [],
            "missing_intervals": missing_intervals,
            "window": {"start": hourly[0].event_time, "end": as_of},
        }

    for bar in four_hour:
        direction = latest_daily_direction(
            daily_breaks, symbol=bar.symbol, as_of=bar.event_time
        )
        if direction is None:
            continue
        funnel[STAGES[0]] += 1
        range_ = causal_daily_dealing_range(
            daily_swings, direction, symbol=bar.symbol, as_of=bar.event_time
        )
        if range_ is None:
            continue
        funnel[STAGES[1]] += 1
        displacement = confirm_internal_displacement(
            bar,
            range_,
            direction,
            h4_swings,
            daily_breaks,
            as_of=bar.available_at,
        )
        if displacement is None:
            continue
        funnel[STAGES[2]] += 1
        created_at = bar.available_at + timedelta(hours=4)
        candidates = gaps_by_created.get(created_at, [])
        owned = owned_four_hour_fvg(displacement, candidates, as_of=as_of)
        provisional_key = (
            bar.symbol,
            direction.value,
            range_.low_swing.event_time,
            range_.high_swing.event_time,
            bar.event_time,
            created_at,
        )
        base = {
            "candidate_id": _candidate_id(provisional_key),
            "symbol": bar.symbol,
            "side": "BUY" if direction is MarketTrend.BULLISH else "SELL",
            "direction": direction.value,
            "range_low_event_time": range_.low_swing.event_time,
            "range_high_event_time": range_.high_swing.event_time,
            "impulse_at": bar.available_at,
            "fvg_created_at": created_at,
        }
        if owned is None:
            lifecycle = (
                "4H_FVG_OWNERSHIP_UNAVAILABLE"
                if created_at <= as_of
                else "PENDING_FVG_AVAILABILITY"
            )
            terminal_at = created_at if created_at <= as_of else as_of
            lifecycles[lifecycle] += 1
            facts.append({**base, "terminal_at": terminal_at, "lifecycle": lifecycle})
            continue
        base["candidate_id"] = _candidate_id(candidate_key(displacement, owned))
        funnel[STAGES[3]] += 1
        if not fvg_in_correct_value_half(owned, range_, direction):
            control = _control_bucket(owned, range_, direction)
            controls[control] += 1
            lifecycle = "WRONG_DAILY_VALUE_HALF"
            lifecycles[lifecycle] += 1
            facts.append({
                **base,
                "terminal_at": owned.created_at,
                "lifecycle": lifecycle,
                "control_bucket": control,
            })
            continue
        funnel[STAGES[4]] += 1
        entry = assess_h1_entry(
            displacement,
            owned,
            hourly,
            four_hour,
            daily_swings,
            daily_breaks,
            as_of=as_of,
        )
        lifecycle = entry.reason
        lifecycles[lifecycle] += 1
        if entry.touch_at is not None:
            funnel[STAGES[5]] += 1
        if entry.rejection_candle is not None:
            funnel[STAGES[6]] += 1
        tags = []
        impulse_at = bar.available_at
        if include_overlaps:
            if _incumbent_overlap(direction, bar, h4_swings):
                tags.append("INCUMBENT_SWEEP_RECLAIM_SAME_BAR")
            if impulse_at in exp0040_times:
                tags.append("EXP0040_BREAKOUT_CONFIRMATION_SAME_BAR")
            if impulse_at in exp0042_times:
                tags.append("EXP0042_REDISPLACEMENT_CONFIRMATION_SAME_BAR")
            if impulse_at in exp0044_times:
                tags.append("EXP0044_REVERSAL_CONFIRMATION_SAME_BAR")
            for tag in tags:
                overlaps[tag] += 1
        fact = {
            **base,
            "terminal_at": entry.decision_at,
            "lifecycle": lifecycle,
            "overlap_tags": tags,
        }
        if entry.raw_rr is not None:
            funnel[STAGES[7]] += 1
            risk_bps = abs(entry.entry - entry.invalidation) / entry.entry * 10_000
            room_bps = abs(entry.destination - entry.entry) / entry.entry * 10_000
            entry_gap_bps = abs(entry.entry - bar.close) / bar.close * 10_000
            fvg_width_bps = (owned.top_price - owned.bottom_price) / entry.entry * 10_000
            midpoint = (owned.top_price + owned.bottom_price) / 2
            half_width = (range_.high_swing.price - range_.low_swing.price) / 2
            value_half_depth = (
                (range_.equilibrium_price - midpoint) / half_width
                if direction is MarketTrend.BULLISH
                else (midpoint - range_.equilibrium_price) / half_width
            )
            row = {
                "symbol": bar.symbol,
                "side": base["side"],
                "terminal_at": entry.decision_at,
                "raw_rr": entry.raw_rr,
                "live_rr": entry.live_rr,
                "structural_risk_bps": risk_bps,
                "destination_room_bps": room_bps,
                "confirmation_to_entry_gap_bps": entry_gap_bps,
                "fvg_width_bps": fvg_width_bps,
                "value_half_depth": value_half_depth,
            }
            geometry.append(row)
            fact.update(row)
        if lifecycle == "ENTRY_CONFIRMED":
            funnel[STAGES[8]] += 1
        facts.append(fact)

    return {
        "funnel": {stage: funnel.get(stage, 0) for stage in STAGES},
        "lifecycles": dict(sorted(lifecycles.items())),
        "reasons": dict(sorted(reasons.items())),
        "overlaps": dict(sorted(overlaps.items())),
        "controls": dict(sorted(controls.items())),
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
        raise ValueError("EXP-0045 causal semantics hash mismatch")
    for pin in contract["overlap_source_pins"].values():
        if sha256(root / pin["path"]) != pin["sha256"]:
            raise ValueError(f"overlap source hash mismatch: {pin['path']}")
    source = json.loads(source_path.read_text(encoding="utf-8"))
    exp0040_semantics_path = root / contract["overlap_source_pins"]["exp0040_causal_semantics"]["path"]
    exp0040_semantics = json.loads(exp0040_semantics_path.read_text(encoding="utf-8"))
    ordered = source["selection"]["symbols_in_registration_rank_order"]
    development = {symbol for rank, symbol in enumerate(ordered, 1) if rank % 5 != 0}
    held_out = set(ordered) - development
    aggregate_funnel = Counter()
    aggregate_lifecycles = Counter()
    aggregate_reasons = Counter()
    aggregate_overlaps = Counter()
    aggregate_controls = Counter()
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
        aggregate_controls.update(result["controls"])
        all_facts.extend(result["facts"])
        all_geometry.extend(result["geometry"])
        starts.append(result["window"]["start"])
        ends.append(result["window"]["end"])
        eligible = sum(item["lifecycle"] == "ENTRY_CONFIRMED" for item in result["facts"])
        rows.append({
            "rank": index,
            "symbol": symbol,
            "partition": "DEVELOPMENT" if symbol in development else "HELD_OUT",
            "internal_4h_displacements": result["funnel"].get(STAGES[2], 0),
            "owned_4h_fvgs": result["funnel"].get(STAGES[3], 0),
            "value_located_fvgs": result["funnel"].get(STAGES[4], 0),
            "h1_rejection_confirmations": result["funnel"].get(STAGES[6], 0),
            "post_slippage_rr_eligible_plans": eligible,
            "missing_intervals": result["missing_intervals"],
        })
        if symbol in prefix_symbols:
            for fraction in fractions:
                length = max(1, int(len(hourly) * fraction))
                prefix = hourly[:length]
                prefix_result = annotate_symbol(
                    prefix, exp0040_semantics, include_overlaps=False
                )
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
        print(f"[{index:03d}/100] {symbol} eligible={eligible}", flush=True)

    dev_start = _time(contract["count_windows"]["development_oos_start_utc"])
    held_start = _time(contract["count_windows"]["held_out_start_utc"])
    end = _time(contract["count_windows"]["entry_end_utc_exclusive"])
    eligible = [item for item in all_facts if item["lifecycle"] == "ENTRY_CONFIRMED"]
    dev = [
        item
        for item in eligible
        if item["symbol"] in development and dev_start <= item["terminal_at"] < end
    ]
    held = [
        item
        for item in eligible
        if item["symbol"] in held_out and held_start <= item["terminal_at"] < end
    ]
    dev_concentration = _concentration(dev)
    held_concentration = _concentration(held)
    gates = contract["sample_gates_for_later_outcome_protocol"]
    stage_values = [aggregate_funnel.get(stage, 0) for stage in STAGES]
    candidate_ids = [item["candidate_id"] for item in all_facts]
    pending = sum(item["lifecycle"] in NONTERMINAL for item in all_facts)
    checks = {
        "development_count": len(dev) >= gates["development_post_slippage_rr_eligible_plans_gte"],
        "development_symbols": dev_concentration["symbol_count"] >= gates["development_symbol_count_gte"],
        "development_concentration": dev_concentration["maximum_single_symbol_share"] is not None and dev_concentration["maximum_single_symbol_share"] <= float(gates["development_max_single_symbol_share_lte"]),
        "held_out_count": len(held) >= gates["held_out_post_slippage_rr_eligible_plans_gte"],
        "held_out_symbols": held_concentration["symbol_count"] >= gates["held_out_symbol_count_gte"],
        "held_out_concentration": held_concentration["maximum_single_symbol_share"] is not None and held_concentration["maximum_single_symbol_share"] <= float(gates["held_out_max_single_symbol_share_lte"]),
        "funnel_monotone": all(right <= left for left, right in zip(stage_values, stage_values[1:])),
        "displacements_reconciled": len(all_facts) == aggregate_funnel.get(STAGES[2], 0),
        "primary_keys_unique": len(candidate_ids) == len(set(candidate_ids)),
        "prefix_invariance": len(prefix_checks) == 6 and all(item["exact_match"] for item in prefix_checks),
        "prefix_comparable_facts_present": all(item["prefix_terminal_facts"] >= contract["prefix_audit"]["minimum_comparable_terminal_facts"] for item in prefix_checks),
        "no_missing_hourly_intervals": sum(item["missing_intervals"] for item in rows) == 0,
        "no_unattributed_pending_state": pending == sum(aggregate_lifecycles.get(reason, 0) for reason in NONTERMINAL),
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
        "fvg_width_bps": _distribution(item["fvg_width_bps"] for item in all_geometry),
        "value_half_depth": _distribution(item["value_half_depth"] for item in all_geometry),
    }
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0045",
        "status": "BLIND_FEASIBILITY_PASSED" if all(checks.values()) else "BLIND_FEASIBILITY_BLOCKED",
        "generated_at": datetime.now(UTC).isoformat(),
        "counts_and_geometry_only": True,
        "outcomes_accessed": False,
        "common_window": {"start": max(starts).isoformat(), "end": min(ends).isoformat()},
        "aggregate": {
            "funnel": {stage: aggregate_funnel.get(stage, 0) for stage in STAGES},
            "lifecycles": dict(sorted(aggregate_lifecycles.items())),
            "reasons": dict(sorted(aggregate_reasons.items())),
            "controls": dict(sorted(aggregate_controls.items())),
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
            "exp0044": "100_SYMBOL_FROZEN_BLIND_ANNOTATOR",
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
