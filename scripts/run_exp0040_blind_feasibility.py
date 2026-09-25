"""Run EXP-0040 causal, outcome-blind candidate-feasibility annotation."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

from cli.main import load_candles
from core.domain import (
    EntryPolicy,
    FVGType,
    MarketTrend,
    SignalSide,
    SwingType,
    TradeSignal,
)
from data.aggregation import TimeframeAggregator
from engine.imbalance import FVGDetector
from engine.structure import StructureBreakDetector, SwingDetector
from risk import CostAwareEntryThresholdPolicy
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


UTC = timezone.utc
EXPERIMENT_DIR = Path("experiments/EXP-0040-mi01-mechanism-identity-charter")
SEMANTICS_FILE = EXPERIMENT_DIR / "causal_semantics_v1.json"


def _latest(items, cutoff):
    eligible = [item for item in items if item.confirmed_at <= cutoff]
    return max(eligible, key=lambda item: item.confirmed_at) if eligible else None


def _body_and_extension(structure_break) -> tuple[float, float]:
    candle = structure_break.breaking_candle
    candle_range = candle.high - candle.low
    if candle_range <= 0:
        return 0.0, 0.0
    body = abs(candle.close - candle.open) / candle_range
    if structure_break.direction is MarketTrend.BULLISH:
        extension = (candle.close - structure_break.broken_swing.price) / candle_range
    else:
        extension = (structure_break.broken_swing.price - candle.close) / candle_range
    return body, extension


def _gap_untouched_at(gap, hourly, cutoff) -> bool:
    later = (
        item for item in hourly
        if gap.created_at < item.available_at <= cutoff
    )
    if gap.fvg_type is FVGType.BULLISH:
        return all(item.low > gap.top_price for item in later)
    return all(item.high < gap.bottom_price for item in later)


def _owned_gap(structure_break, hourly, gaps):
    expected = (
        FVGType.BULLISH
        if structure_break.direction is MarketTrend.BULLISH
        else FVGType.BEARISH
    )
    candidates = [
        gap for gap in gaps
        if gap.fvg_type is expected
        and structure_break.event_time < gap.created_at <= structure_break.confirmed_at
        and _gap_untouched_at(gap, hourly, structure_break.confirmed_at)
    ]
    return min(
        candidates,
        key=lambda item: (item.created_at, item.bottom_price, item.top_price),
        default=None,
    )


def _destination(daily_swings, structure_break, entry):
    expected = (
        SwingType.SWING_HIGH
        if structure_break.direction is MarketTrend.BULLISH
        else SwingType.SWING_LOW
    )
    candidates = [
        item for item in daily_swings
        if item.confirmed_at <= structure_break.confirmed_at
        and item.swing_type is expected
        and (
            item.price > entry
            if structure_break.direction is MarketTrend.BULLISH
            else item.price < entry
        )
    ]
    return min(candidates, key=lambda item: abs(item.price - entry), default=None)


def _acceptance_loss(structure_break, four_hour, expiry_at):
    level = structure_break.broken_swing.price
    for candle in four_hour:
        if not structure_break.confirmed_at < candle.available_at <= expiry_at:
            continue
        lost = (
            candle.close <= level
            if structure_break.direction is MarketTrend.BULLISH
            else candle.close >= level
        )
        if lost:
            return candle.available_at
    return None


def _lifecycle(signal, hourly, four_hour, level, validity_hours):
    expiry_at = signal.created_at + timedelta(hours=validity_hours)
    loss_at = _acceptance_loss(level, four_hour, expiry_at)
    touched = False
    eligible = [
        item for item in hourly
        if signal.created_at < item.available_at <= expiry_at
    ]
    for candle in eligible:
        stop_touched = (
            candle.low <= signal.stop_loss
            if signal.side is SignalSide.BUY
            else candle.high >= signal.stop_loss
        )
        if stop_touched:
            return "STRUCTURALLY_INVALIDATED", candle.available_at
        if loss_at is not None and loss_at <= candle.available_at:
            return "ACCEPTANCE_LOST", loss_at
        entry_touched = candle.low <= signal.entry_price <= candle.high
        if not entry_touched:
            continue
        touched = True
        rejected = (
            candle.close > signal.entry_price and candle.close > candle.open
            if signal.side is SignalSide.BUY
            else candle.close < signal.entry_price and candle.close < candle.open
        )
        if not rejected:
            continue
        valid = (
            signal.stop_loss < candle.close < signal.take_profit
            if signal.side is SignalSide.BUY
            else signal.take_profit < candle.close < signal.stop_loss
        )
        if not valid:
            return "CONFIRMATION_GEOMETRY_INVALID", candle.available_at
        rr = abs(signal.take_profit - candle.close) / abs(candle.close - signal.stop_loss)
        if rr < 1.5:
            return "CONFIRMATION_RR_BELOW_MINIMUM", candle.available_at
        return "CONFIRMED", candle.available_at
    observed_until = hourly[-1].available_at
    if observed_until < expiry_at:
        return ("PENDING_AFTER_TOUCH" if touched else "PENDING_UNTOUCHED"), observed_until
    return ("TOUCHED_WITHOUT_REJECTION" if touched else "EXPIRED_UNTOUCHED"), expiry_at


def annotate_symbol(hourly, semantics, *, include_trade_geometry=False):
    aggregator = TimeframeAggregator()
    daily = aggregator.aggregate_candles(hourly, "1d")
    four_hour = aggregator.aggregate_candles(hourly, "4h")
    swing_detector = SwingDetector(left_bars=2, right_bars=2)
    break_detector = StructureBreakDetector()
    daily_swings = swing_detector.detect_swings(daily)
    daily_breaks = break_detector.detect_breaks(daily, daily_swings, resolve_overlaps=True)
    h4_swings = swing_detector.detect_swings(four_hour)
    h4_breaks = break_detector.detect_breaks(four_hour, h4_swings, resolve_overlaps=True)
    gaps = FVGDetector().detect_fvgs(hourly)
    identity = semantics["identity"]
    economics_config = semantics["economics"]
    economics = CostAwareEntryThresholdPolicy(
        commission_rate=economics_config["commission_rate"],
        slippage_rate=economics_config["slippage_rate"],
        max_stop_cost_r=economics_config["maximum_stop_cost_r"],
        min_net_reward_r=economics_config["minimum_net_reward_r"],
        min_gross_reward_r=economics_config["minimum_gross_reward_r"],
        policy_version=economics_config["policy_version"],
    )
    hourly_by_available = {item.available_at: item for item in hourly}
    funnel = Counter({"FOUR_HOUR_STRUCTURE_BREAK": len(h4_breaks)})
    reasons = Counter()
    lifecycles = Counter()
    plans = []

    for item in h4_breaks:
        daily_break = _latest(daily_breaks, item.confirmed_at)
        if daily_break is None:
            reasons["DAILY_STRUCTURE_UNAVAILABLE"] += 1
            continue
        if daily_break.direction is not item.direction:
            reasons["DAILY_DIRECTION_MISMATCH"] += 1
            continue
        funnel["DAILY_DIRECTION_ALIGNED"] += 1
        body, extension = _body_and_extension(item)
        if body < identity["minimum_body_fraction"]:
            reasons["BREAKOUT_DISPLACEMENT_BODY_ABSENT"] += 1
            continue
        if extension < identity["minimum_break_extension_fraction"]:
            reasons["BREAKOUT_EXTENSION_ABSENT"] += 1
            continue
        funnel["FOUR_HOUR_DISPLACEMENT"] += 1

        # A close cannot simultaneously be beyond and reclaimed through the
        # same scalar level. Keep the check explicit so later semantic changes
        # fail closed rather than silently merging playbook identities.
        level = item.broken_swing.price
        collision = (
            item.breaking_candle.close > level
            and item.breaking_candle.close <= level
            if item.direction is MarketTrend.BULLISH
            else item.breaking_candle.close < level
            and item.breaking_candle.close >= level
        )
        if collision:
            reasons["RECLAIM_ACCEPTANCE_COLLISION"] += 1
            continue
        funnel["MUTUALLY_EXCLUSIVE_ACCEPTANCE"] += 1

        gap = _owned_gap(item, hourly, gaps)
        if gap is None:
            reasons["FIRST_RETEST_LOCATION_UNAVAILABLE"] += 1
            continue
        funnel["FIRST_LOCATION_AVAILABLE"] += 1
        side = SignalSide.BUY if item.direction is MarketTrend.BULLISH else SignalSide.SELL
        entry = gap.top_price if side is SignalSide.BUY else gap.bottom_price
        stop = item.breaking_candle.low if side is SignalSide.BUY else item.breaking_candle.high
        stop_beyond_gap = stop < gap.bottom_price if side is SignalSide.BUY else stop > gap.top_price
        if not stop_beyond_gap:
            reasons["STRUCTURAL_INVALIDATION_INVALID"] += 1
            continue
        target_swing = _destination(daily_swings, item, entry)
        if target_swing is None:
            reasons["EXTERNAL_DESTINATION_UNAVAILABLE"] += 1
            continue
        target = target_swing.price
        valid = stop < entry < target if side is SignalSide.BUY else target < entry < stop
        if not valid:
            reasons["INVALID_PRICE_GEOMETRY"] += 1
            continue
        trigger = hourly_by_available.get(item.confirmed_at)
        if trigger is None:
            reasons["DATA_UNAVAILABLE"] += 1
            continue
        rr = abs(target - entry) / abs(entry - stop)
        signal = TradeSignal(
            symbol=item.symbol,
            timeframe="1h",
            side=side,
            entry_price=entry,
            stop_loss=stop,
            take_profit=target,
            risk_reward_ratio=rr,
            trigger_candle=trigger,
            created_at=item.confirmed_at,
            setup_type="HTF_BREAKOUT_RETEST_CONTINUATION",
            entry_policy=EntryPolicy.PROXIMAL_EDGE,
            htf_trend_aligned=True,
        )
        decision = economics.evaluate(signal)
        if not decision.approved:
            reasons[decision.reason_code] += 1
            continue
        funnel["TARGET_ROOM_COST_APPROVED"] += 1
        status, decided_at = _lifecycle(
            signal,
            hourly,
            four_hour,
            item,
            semantics["entry_confirmation"]["validity_hours"],
        )
        lifecycles[status] += 1
        plan = {
            "symbol": item.symbol,
            "side": side.value,
            "created_at": item.confirmed_at,
            "decided_at": decided_at,
            "lifecycle": status,
        }
        if include_trade_geometry:
            plan.update({
                "entry_reference": entry,
                "stop_loss": stop,
                "take_profit": target,
                "breakout_confirmed_at": item.confirmed_at,
            })
        plans.append(plan)

    funnel["PLANS"] = len(plans)
    funnel["CONFIRMED"] = lifecycles["CONFIRMED"]
    return {
        "funnel": dict(sorted(funnel.items())),
        "reasons": dict(sorted(reasons.items())),
        "lifecycles": dict(sorted(lifecycles.items())),
        "plans": plans,
        "window": {
            "start": hourly[0].event_time,
            "end": hourly[-1].available_at,
        },
    }


def _iso(value):
    return value.isoformat() if isinstance(value, datetime) else value


def run(root: Path, semantics_path: Path) -> dict:
    semantics = json.loads(semantics_path.read_text(encoding="utf-8"))
    source_manifest_path = root / semantics["data"]["source_manifest"]
    if sha256(source_manifest_path) != semantics["data"]["source_manifest_sha256"]:
        raise ValueError("source manifest hash differs from frozen semantics")
    source = json.loads(source_manifest_path.read_text(encoding="utf-8"))
    development = set(semantics["data"]["development_symbols"])
    held_out = set(semantics["data"]["held_out_symbols"])
    if development & held_out or development | held_out != set(source["universe_selection"]["symbols"]):
        raise ValueError("development and held-out partitions must be disjoint and exhaustive")

    aggregate_funnel = Counter()
    aggregate_reasons = Counter()
    aggregate_lifecycles = Counter()
    symbol_rows = []
    all_plans = []
    starts = []
    ends = []
    dataset_hashes = {}
    for symbol in source["universe_selection"]["symbols"]:
        dataset = source["datasets"][symbol]
        path = root / dataset["path"]
        actual_hash = sha256(path)
        if actual_hash != dataset["sha256"]:
            raise ValueError(f"dataset hash differs from registration: {symbol}")
        dataset_hashes[symbol] = actual_hash
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        result = annotate_symbol(hourly, semantics)
        aggregate_funnel.update(result["funnel"])
        aggregate_reasons.update(result["reasons"])
        aggregate_lifecycles.update(result["lifecycles"])
        all_plans.extend(result["plans"])
        starts.append(result["window"]["start"])
        ends.append(result["window"]["end"])
        symbol_rows.append({
            "symbol": symbol,
            "partition": "DEVELOPMENT" if symbol in development else "HELD_OUT",
            "funnel": result["funnel"],
            "reasons": result["reasons"],
            "lifecycles": result["lifecycles"],
        })

    ordered_times = sorted(item["created_at"] for item in all_plans)
    intervals = [
        (current - previous).total_seconds() / 3600
        for previous, current in zip(ordered_times, ordered_times[1:])
    ]
    common_start = max(starts)
    common_end = min(ends)
    years = (common_end - common_start).total_seconds() / (365.25 * 86400)
    sides = Counter(item["side"] for item in all_plans)
    symbols = Counter(item["symbol"] for item in all_plans)
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0040",
        "status": "OUTCOME_BLIND_FEASIBILITY_COMPLETE",
        "generated_at": datetime.now(UTC).isoformat(),
        "policy_version": semantics["policy_version"],
        "common_window": {"start": common_start.isoformat(), "end": common_end.isoformat()},
        "aggregate": {
            "funnel": dict(sorted(aggregate_funnel.items())),
            "reasons": dict(sorted(aggregate_reasons.items())),
            "lifecycles": dict(sorted(aggregate_lifecycles.items())),
            "plans_per_year": len(all_plans) / years if years else 0.0,
            "median_interarrival_hours": median(intervals) if intervals else None,
            "maximum_drought_hours": max(intervals, default=None),
            "side_concentration": dict(sorted(sides.items())),
            "symbol_concentration": dict(sorted(symbols.items())),
        },
        "symbols": symbol_rows,
        "causality": {
            "strict_closed_bar_only": True,
            "prefix_test_required": True,
            "future_price_results_read": False,
        },
        "decision_boundary": {
            "outcome_replay_authorized": False,
            "runtime_change_authorized": False,
            "live_orders_authorized": False,
            "note": "Counts establish only causal supply and selectivity; they do not establish edge.",
        },
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "semantics_sha256": sha256(semantics_path),
            "source_manifest_sha256": sha256(source_manifest_path),
            "dataset_hashes": dataset_hashes,
        },
    }


def markdown(payload: dict) -> str:
    aggregate = payload["aggregate"]
    funnel = "\n".join(f"- `{key}`: {value}" for key, value in aggregate["funnel"].items())
    reasons = "\n".join(f"- `{key}`: {value}" for key, value in aggregate["reasons"].items()) or "- None"
    lifecycle = "\n".join(f"- `{key}`: {value}" for key, value in aggregate["lifecycles"].items()) or "- None"
    rows = "\n".join(
        f"| {item['symbol']} | {item['partition']} | {item['funnel'].get('PLANS', 0)} | {item['lifecycles'].get('CONFIRMED', 0)} |"
        for item in payload["symbols"]
    )
    return f"""# EXP-0040 — Outcome-Blind Causal Feasibility

Status: **{payload['status']}**

This report measures only causal candidate supply, attribution, and lifecycle.
It reads no future price result and makes no edge or profitability claim.

## Funnel

{funnel}

## Lifecycle

{lifecycle}

## Rejection attribution

{reasons}

## Symbol partitions

| Symbol | Partition | Plans | Confirmed |
| --- | --- | ---: | ---: |
{rows}

## Frequency

- Plans/year: {aggregate['plans_per_year']:.2f}
- Median interarrival: {aggregate['median_interarrival_hours']} hours
- Maximum drought: {aggregate['maximum_drought_hours']} hours

The held-out labels reserve later price-result access; this count-only pass does
not select a symbol, threshold, route, or parameter. Runtime and live-order
authority remain closed.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--semantics", default=str(SEMANTICS_FILE))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    semantics_path = root / args.semantics
    payload = run(root, semantics_path)
    output_dir = semantics_path.parent
    (output_dir / "blind_feasibility_report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True, default=_iso) + "\n",
        encoding="utf-8",
    )
    (output_dir / "blind_feasibility_report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps(payload["aggregate"], indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
