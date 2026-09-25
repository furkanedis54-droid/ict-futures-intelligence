"""Execute the single preregistered EXP-0038 chronological OOS replay.

Do not run this against the frozen real cohort until this source, its tests,
the funding manifest, and the RA-04 protocol are committed.  The runner opens
development-OOS outcomes first and accesses held-out symbols only when exactly
one development candidate clears every frozen gate.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from decimal import Decimal
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
from typing import Any, Iterable

try:
    from scripts.run_exp0038_blind_annotation import MinuteBar, load_bars
    from scripts.run_exp0038_entry_funnel import DEFINITIONS_PATH, prepare_funnel_inputs
    from scripts.run_exp0038_trade_plan_feasibility import (
        ROOT,
        _invalidated_before_entry,
        daily_structure,
        daily_trend_at,
        entry_facts_for_opportunity,
        opportunity_contexts,
    )
    from scripts.validate_exp0038_trade_plan_semantics import (
        structural_invalidation,
        target_price,
    )
except ModuleNotFoundError:
    from run_exp0038_blind_annotation import MinuteBar, load_bars
    from run_exp0038_entry_funnel import DEFINITIONS_PATH, prepare_funnel_inputs
    from run_exp0038_trade_plan_feasibility import (
        ROOT,
        _invalidated_before_entry,
        daily_structure,
        daily_trend_at,
        entry_facts_for_opportunity,
        opportunity_contexts,
    )
    from validate_exp0038_trade_plan_semantics import (
        structural_invalidation,
        target_price,
    )


EXPERIMENT = ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification"
PROTOCOL_PATH = EXPERIMENT / "oos_protocol_v1.json"
FAMILY_PATH = EXPERIMENT / "experiment_family_v1.json"
MINUTE_MANIFEST_PATH = EXPERIMENT / "minute_cohort_manifest_v1.json"
FUNDING_MANIFEST_PATH = EXPERIMENT / "funding_cohort_manifest_v1.json"
ANOMALY_REPORT_PATH = EXPERIMENT / "minute_anomaly_audit_report.json"
REPORT_PATH = EXPERIMENT / "oos_replay_report.json"


@dataclass(frozen=True, slots=True)
class ReplayPlan:
    opportunity_id: str
    symbol: str
    direction: str
    route: str
    location_family: str
    location_timeframe: str
    location_created_at: datetime
    reference_entry_at: datetime
    reference_entry: Decimal
    invalidation: Decimal
    window_end: datetime


@dataclass(frozen=True, slots=True)
class RawExit:
    reason: str
    price: Decimal
    event_time: datetime
    available_at: datetime


@dataclass(frozen=True, slots=True)
class FundingEvent:
    funding_time: datetime
    funding_rate: Decimal
    mark_price: Decimal


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def canonical_plan_id(plan: ReplayPlan) -> str:
    value = "|".join((
        plan.opportunity_id,
        plan.route,
        plan.location_family,
        plan.location_timeframe,
        plan.location_created_at.isoformat(),
        plan.reference_entry_at.isoformat(),
        str(plan.reference_entry),
        str(plan.invalidation),
    ))
    return hashlib.sha256(value.encode()).hexdigest()


def _dedup_key(plan: ReplayPlan) -> tuple[Any, ...]:
    family_order = {"FVG": 0, "ORDER_BLOCK": 1}
    timeframe_order = {"5m": 0, "15m": 1}
    return (
        plan.reference_entry_at,
        family_order.get(plan.location_family, 99),
        timeframe_order.get(plan.location_timeframe, 99),
        plan.location_created_at,
        canonical_plan_id(plan),
    )


def deduplicate_opportunity_plans(
    plans: Iterable[ReplayPlan], route_precedence: Iterable[str]
) -> list[ReplayPlan]:
    """Apply the frozen within-route and controlled-union ordering."""
    by_route: dict[str, ReplayPlan] = {}
    for plan in plans:
        current = by_route.get(plan.route)
        if current is None or _dedup_key(plan) < _dedup_key(current):
            by_route[plan.route] = plan
    selected = [by_route[key] for key in sorted(by_route)]
    precedence = {route: index for index, route in enumerate(route_precedence)}
    if selected:
        union_source = min(
            selected,
            key=lambda item: (
                item.reference_entry_at,
                precedence.get(item.route, 99),
                canonical_plan_id(item),
            ),
        )
        selected.append(replace(union_source, route="CONTROLLED_UNION"))
    return selected


def generate_plans(
    bars: tuple[MinuteBar, ...], definitions: dict[str, Any], *, symbol: str,
    route_precedence: Iterable[str],
) -> list[ReplayPlan]:
    prepared = prepare_funnel_inputs(bars, symbol=symbol)
    contexts, _ = opportunity_contexts(bars, definitions)
    swings, _ = daily_structure(bars, symbol=symbol)
    minute_by_event = {bar.event_time: bar for bar in bars}
    available_times = [bar.available_at for bar in bars]
    plans: list[ReplayPlan] = []
    for context in contexts:
        opportunity = context.opportunity
        trend, _ = daily_trend_at(swings, opportunity.raid_available_at)
        if trend != opportunity.direction:
            continue
        variants: list[ReplayPlan] = []
        for fact in entry_facts_for_opportunity(opportunity, prepared):
            if fact.confirmation_at >= opportunity.window_end:
                continue
            reference = minute_by_event.get(fact.confirmation_at)
            if reference is None:
                continue
            entry = reference.open
            invalidation = structural_invalidation(
                opportunity.direction,
                context.raid_extreme,
                fact.location.lower,
                fact.location.upper,
            )
            if not (
                (opportunity.direction == "BULLISH" and entry > invalidation)
                or (opportunity.direction == "BEARISH" and entry < invalidation)
            ):
                continue
            if _invalidated_before_entry(
                direction=opportunity.direction,
                invalidation=invalidation,
                raid_available_at=opportunity.raid_available_at,
                entry_at=fact.confirmation_at,
                bars=bars,
                available_times=available_times,
            ):
                continue
            opportunity_id = (
                f"{symbol}:{opportunity.local_date.isoformat()}:{opportunity.raid_side}"
            )
            variants.append(ReplayPlan(
                opportunity_id=opportunity_id,
                symbol=symbol,
                direction=opportunity.direction,
                route=fact.route,
                location_family=fact.location_family,
                location_timeframe=fact.location_timeframe,
                location_created_at=fact.location.created_at,
                reference_entry_at=fact.confirmation_at,
                reference_entry=entry,
                invalidation=invalidation,
                window_end=opportunity.window_end,
            ))
        plans.extend(deduplicate_opportunity_plans(variants, route_precedence))
    return plans


def raw_exit(
    plan: ReplayPlan, bars: tuple[MinuteBar, ...], target_r: Decimal
) -> RawExit | None:
    event_times = [bar.event_time for bar in bars]
    start = bisect_left(event_times, plan.reference_entry_at)
    stop = bisect_left(event_times, plan.window_end)
    path = bars[start:stop]
    if not path or path[0].event_time != plan.reference_entry_at:
        return None
    target = target_price(
        plan.direction, plan.reference_entry, plan.invalidation, target_r
    )
    for bar in path:
        if plan.direction == "BULLISH":
            stop_hit = bar.low <= plan.invalidation
            target_hit = bar.high >= target
            if stop_hit:
                price = min(bar.open, plan.invalidation)
                return RawExit("STOP", price, bar.event_time, bar.available_at)
            if target_hit:
                return RawExit("TARGET", target, bar.event_time, bar.available_at)
        else:
            stop_hit = bar.high >= plan.invalidation
            target_hit = bar.low <= target
            if stop_hit:
                price = max(bar.open, plan.invalidation)
                return RawExit("STOP", price, bar.event_time, bar.available_at)
            if target_hit:
                return RawExit("TARGET", target, bar.event_time, bar.available_at)
    closed_before_end = [bar for bar in path if bar.available_at < plan.window_end]
    if not closed_before_end:
        return None
    final = closed_before_end[-1]
    return RawExit("TIME", final.close, final.event_time, final.available_at)


def load_funding(path: Path) -> tuple[FundingEvent, ...]:
    events: list[FundingEvent] = []
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            events.append(FundingEvent(
                funding_time=parse_time(row["funding_time"]),
                funding_rate=Decimal(row["funding_rate"]),
                mark_price=Decimal(row["mark_price"]),
            ))
    return tuple(events)


def funding_cashflow(
    plan: ReplayPlan,
    exit_: RawExit,
    events: tuple[FundingEvent, ...],
    multiplier: int,
) -> Decimal:
    """Return signed unit-quantity cashflow; only adverse debits are stressed."""
    side = Decimal("-1") if plan.direction == "BULLISH" else Decimal("1")
    total = Decimal("0")
    for event in events:
        if not plan.reference_entry_at < event.funding_time <= exit_.available_at:
            continue
        cash = side * event.funding_rate * event.mark_price
        total += cash * multiplier if cash < 0 else cash
    return total


def net_r(
    plan: ReplayPlan,
    exit_: RawExit,
    funding: tuple[FundingEvent, ...],
    *,
    multiplier: int,
    commission: Decimal,
    slippage: Decimal,
) -> Decimal:
    risk = abs(plan.reference_entry - plan.invalidation)
    slip = slippage * multiplier
    fee = commission * multiplier
    if plan.direction == "BULLISH":
        entry = plan.reference_entry * (Decimal("1") + slip)
        exit_price = exit_.price * (Decimal("1") - slip)
        gross = exit_price - entry
    else:
        entry = plan.reference_entry * (Decimal("1") - slip)
        exit_price = exit_.price * (Decimal("1") + slip)
        gross = entry - exit_price
    commissions = fee * (entry + exit_price)
    funding_value = funding_cashflow(plan, exit_, funding, multiplier)
    return (gross - commissions + funding_value) / risk


def intersects_suspect(
    plan: ReplayPlan, exit_: RawExit, suspect_times: tuple[datetime, ...]
) -> bool:
    left = bisect_left(suspect_times, plan.reference_entry_at)
    return left < len(suspect_times) and suspect_times[left] <= exit_.event_time


def effective_sample_size(values: list[float]) -> float:
    """AR(1)-adjusted N, clamped to [1, N], frozen before real outcome access."""
    count = len(values)
    if count < 2:
        return float(count)
    mean = statistics.fmean(values)
    denominator = sum((value - mean) ** 2 for value in values)
    if denominator == 0:
        return float(count)
    rho = sum(
        (values[index] - mean) * (values[index - 1] - mean)
        for index in range(1, count)
    ) / denominator
    rho = max(-0.99, min(0.99, rho))
    estimate = count * (1.0 - rho) / (1.0 + rho)
    return max(1.0, min(float(count), estimate))


def cluster_bootstrap(
    records: list[dict[str, Any]], *, replicates: int, seed: int
) -> tuple[float, float]:
    clusters: dict[str, list[float]] = defaultdict(list)
    for record in records:
        entry = parse_time(record["entry_at"])
        iso_year, iso_week, _ = entry.isocalendar()
        clusters[f"{iso_year}-W{iso_week:02d}"].append(record["net_r_2x"])
    keys = sorted(clusters)
    if not keys:
        return math.nan, math.nan
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(replicates):
        values = [
            value
            for _index in range(len(keys))
            for value in clusters[rng.choice(keys)]
        ]
        means.append(statistics.fmean(values))
    means.sort()
    lower = means[max(0, int(0.05 * len(means)) - 1)]
    p_value = (1 + sum(value <= 0 for value in means)) / (len(means) + 1)
    return lower, p_value


def summarize(records: list[dict[str, Any]], *, replicates: int, seed: int) -> dict[str, Any]:
    ordered = sorted(records, key=lambda item: (item["entry_at"], item["symbol"], item["opportunity_id"]))
    values = [item["net_r_2x"] for item in ordered]
    lower, p_value = cluster_bootstrap(ordered, replicates=replicates, seed=seed)
    equity = drawdown = peak = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    gains = sum(value for value in values if value > 0)
    losses = -sum(value for value in values if value < 0)
    timestamps = [parse_time(item["entry_at"]) for item in ordered]
    drought = max(
        ((current - previous).total_seconds() / 3600 for previous, current in zip(timestamps, timestamps[1:])),
        default=None,
    )
    return {
        "trade_count": len(ordered),
        "effective_sample_size": round(effective_sample_size(values), 6),
        "mean_net_r_1x": round(statistics.fmean(item["net_r_1x"] for item in ordered), 8) if ordered else None,
        "mean_net_r_2x": round(statistics.fmean(values), 8) if ordered else None,
        "mean_net_r_3x": round(statistics.fmean(item["net_r_3x"] for item in ordered), 8) if ordered else None,
        "median_net_r_2x": round(statistics.median(values), 8) if ordered else None,
        "mean_net_r_2x_lower_95": round(lower, 8) if ordered else None,
        "one_sided_p_value": round(p_value, 8) if ordered else None,
        "profit_factor_2x": round(gains / losses, 8) if losses else ("INF" if gains else None),
        "max_drawdown_2x_r": round(drawdown, 8),
        "win_rate_2x_descriptive": round(sum(value > 0 for value in values) / len(values), 8) if values else None,
        "longest_drought_hours": round(drought, 4) if drought is not None else None,
        "exit_reasons": dict(sorted(_counts(item["exit_reason"] for item in ordered).items())),
    }


def _counts(values: Iterable[str]) -> dict[str, int]:
    result: dict[str, int] = defaultdict(int)
    for value in values:
        result[value] += 1
    return dict(result)


def holm_adjust(p_values: dict[str, float]) -> dict[str, float]:
    ordered = sorted(p_values.items(), key=lambda item: (item[1], item[0]))
    total = len(ordered)
    adjusted: dict[str, float] = {}
    running = 0.0
    for index, (cell, value) in enumerate(ordered):
        running = max(running, min(1.0, (total - index) * value))
        adjusted[cell] = running
    return adjusted


def passes_gates(summary: dict[str, Any], adjusted_p: float, gates: dict[str, Any]) -> bool:
    profit_factor = summary["profit_factor_2x"]
    profit_value = math.inf if profit_factor == "INF" else (profit_factor or 0.0)
    return all((
        summary["trade_count"] >= gates["minimum_distinct_opportunities"],
        summary["effective_sample_size"] >= gates["minimum_effective_sample_size"],
        adjusted_p < float(gates.get("holm_adjusted_p_lt", "1")),
        (summary["mean_net_r_2x_lower_95"] or -math.inf) > 0,
        profit_value > 1,
        summary["max_drawdown_2x_r"] <= float(gates["max_drawdown_2x_r_lte"]),
        (summary["mean_net_r_3x"] or -math.inf) > 0,
    ))


def replay_plan(
    plan: ReplayPlan,
    bars: tuple[MinuteBar, ...],
    funding: tuple[FundingEvent, ...],
    suspect_times: tuple[datetime, ...],
    target_r: Decimal,
    commission: Decimal,
    slippage: Decimal,
) -> tuple[dict[str, Any] | None, str | None]:
    exit_ = raw_exit(plan, bars, target_r)
    if exit_ is None:
        return None, "DATA_UNAVAILABLE"
    if intersects_suspect(plan, exit_, suspect_times):
        return None, "SUSPECT_PATH_QUARANTINED"
    return {
        "opportunity_id": plan.opportunity_id,
        "symbol": plan.symbol,
        "route": plan.route,
        "target_r": str(target_r),
        "entry_at": plan.reference_entry_at.isoformat(),
        "exit_at": exit_.available_at.isoformat(),
        "exit_reason": exit_.reason,
        "net_r_1x": float(net_r(plan, exit_, funding, multiplier=1, commission=commission, slippage=slippage)),
        "net_r_2x": float(net_r(plan, exit_, funding, multiplier=2, commission=commission, slippage=slippage)),
        "net_r_3x": float(net_r(plan, exit_, funding, multiplier=3, commission=commission, slippage=slippage)),
    }, None


def git_revision() -> str:
    return subprocess.check_output(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()


def build_report() -> dict[str, Any]:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    family = json.loads(FAMILY_PATH.read_text(encoding="utf-8"))
    minute_manifest = json.loads(MINUTE_MANIFEST_PATH.read_text(encoding="utf-8"))
    funding_manifest = json.loads(FUNDING_MANIFEST_PATH.read_text(encoding="utf-8"))
    anomalies = json.loads(ANOMALY_REPORT_PATH.read_text(encoding="utf-8"))
    definitions = json.loads(DEFINITIONS_PATH.read_text(encoding="utf-8"))
    routes = protocol["confirmatory_family"]["routes"]
    targets = tuple(Decimal(value) for value in protocol["confirmatory_family"]["targets_r"])
    precedence = family["controlled_union"]["same_timestamp_route_precedence"]
    start_oos = parse_time(protocol["data_window"]["chronological_oos_start_utc"])
    end_oos = parse_time(protocol["data_window"]["chronological_oos_end_utc_exclusive"])
    commission = Decimal(protocol["cost_model"]["base_commission_fraction_per_fill"])
    slippage = Decimal(protocol["cost_model"]["base_adverse_slippage_fraction_per_fill"])
    replicates = 10000
    seed = int(protocol["metrics"]["bootstrap_seed"])

    development_records: dict[str, list[dict[str, Any]]] = defaultdict(list)
    exclusions: dict[str, int] = defaultdict(int)
    for symbol in minute_manifest["selection"]["development_symbols"]:
        minute_meta = minute_manifest["datasets"][symbol]
        funding_meta = funding_manifest["datasets"][symbol]
        minute_path, funding_path = ROOT / minute_meta["path"], ROOT / funding_meta["path"]
        if sha256(minute_path) != minute_meta["sha256"] or sha256(funding_path) != funding_meta["sha256"]:
            raise RuntimeError(f"input hash mismatch: {symbol}")
        bars = load_bars(minute_path)
        funding = load_funding(funding_path)
        suspect = tuple(sorted(parse_time(value) for value in anomalies["per_symbol"][symbol]["suspect_timestamps"]))
        plans = generate_plans(bars, definitions, symbol=symbol, route_precedence=precedence)
        for plan in plans:
            if not start_oos <= plan.reference_entry_at < end_oos:
                continue
            for target in targets:
                record, reason = replay_plan(plan, bars, funding, suspect, target, commission, slippage)
                cell = f"{plan.route}|{target}R"
                if record is None:
                    exclusions[reason or "UNKNOWN"] += 1
                else:
                    development_records[cell].append(record)

    summaries = {
        cell: summarize(development_records.get(cell, []), replicates=replicates, seed=seed + index)
        for index, cell in enumerate(f"{route}|{target}R" for route in routes for target in targets)
    }
    adjusted = holm_adjust({cell: (summary["one_sided_p_value"] or 1.0) for cell, summary in summaries.items()})
    gates = protocol["development_oos_gates"]
    passing: list[str] = []
    for cell, summary in summaries.items():
        summary["holm_adjusted_p_value"] = round(adjusted[cell], 8)
        summary["passes_all_development_gates"] = passes_gates(summary, adjusted[cell], gates)
        if summary["passes_all_development_gates"]:
            passing.append(cell)
    canonical = {f"{route}|{target}R": index for index, (route, target) in enumerate((r, t) for r in routes for t in targets)}
    locked = min(
        passing,
        key=lambda cell: (
            -summaries[cell]["mean_net_r_2x_lower_95"],
            summaries[cell]["max_drawdown_2x_r"],
            canonical[cell],
        ),
        default=None,
    )

    held_out_accessed = locked is not None
    held_summary = None
    held_pass = False
    held_exclusions: dict[str, int] = defaultdict(int)
    if locked is not None:
        locked_route, target_text = locked.split("|")
        locked_target = Decimal(target_text[:-1])
        held_records: list[dict[str, Any]] = []
        for symbol in minute_manifest["selection"]["held_out_symbols"]:
            minute_meta = minute_manifest["datasets"][symbol]
            funding_meta = funding_manifest["datasets"][symbol]
            minute_path, funding_path = ROOT / minute_meta["path"], ROOT / funding_meta["path"]
            if sha256(minute_path) != minute_meta["sha256"] or sha256(funding_path) != funding_meta["sha256"]:
                raise RuntimeError(f"input hash mismatch: {symbol}")
            bars = load_bars(minute_path)
            funding = load_funding(funding_path)
            suspect = tuple(sorted(parse_time(value) for value in anomalies["per_symbol"][symbol]["suspect_timestamps"]))
            plans = generate_plans(bars, definitions, symbol=symbol, route_precedence=precedence)
            for plan in plans:
                if plan.route != locked_route:
                    continue
                record, reason = replay_plan(plan, bars, funding, suspect, locked_target, commission, slippage)
                if record is None:
                    held_exclusions[reason or "UNKNOWN"] += 1
                else:
                    held_records.append(record)
        held_summary = summarize(held_records, replicates=replicates, seed=seed + 100)
        held_gates = protocol["held_out_confirmation_gates"]
        profit_factor = held_summary["profit_factor_2x"]
        profit_value = math.inf if profit_factor == "INF" else (profit_factor or 0.0)
        held_pass = all((
            held_summary["trade_count"] >= held_gates["minimum_distinct_opportunities"],
            held_summary["effective_sample_size"] >= held_gates["minimum_effective_sample_size"],
            (held_summary["mean_net_r_2x_lower_95"] or -math.inf) > 0,
            profit_value > 1,
            held_summary["max_drawdown_2x_r"] <= float(held_gates["max_drawdown_2x_r_lte"]),
            (held_summary["mean_net_r_3x"] or -math.inf) >= 0,
        ))

    if locked is None:
        decision = "INCONCLUSIVE"
        reason = "NO_DEVELOPMENT_CELL_CLEARED_ALL_FROZEN_GATES"
    elif held_summary is None or held_summary["trade_count"] < protocol["held_out_confirmation_gates"]["minimum_distinct_opportunities"]:
        decision = "INCONCLUSIVE"
        reason = "HELD_OUT_SAMPLE_OR_DATA_INSUFFICIENT"
    elif held_pass:
        decision = "ACCEPT_FOR_SEPARATE_FORWARD_SHADOW"
        reason = "LOCKED_CELL_PASSED_DEVELOPMENT_AND_HELD_OUT_GATES"
    else:
        decision = "REJECT"
        reason = "LOCKED_CELL_FAILED_HELD_OUT_EDGE_OR_ROBUSTNESS_GATE"

    return {
        "schema_version": 1,
        "experiment_id": "EXP-0038",
        "status": "OOS_REPLAY_COMPLETE",
        "authority": "OFFLINE_OOS_REPLAY_ONLY",
        "run_at": datetime.now(timezone.utc).isoformat(),
        "code_revision": git_revision(),
        "source_sha256": sha256(Path(__file__)),
        "input_hashes": {
            "protocol": sha256(PROTOCOL_PATH),
            "family": sha256(FAMILY_PATH),
            "minute_manifest": sha256(MINUTE_MANIFEST_PATH),
            "funding_manifest": sha256(FUNDING_MANIFEST_PATH),
            "anomaly_report": sha256(ANOMALY_REPORT_PATH),
            "definitions": sha256(DEFINITIONS_PATH),
        },
        "development_oos": {
            "cells": summaries,
            "exclusions": dict(sorted(exclusions.items())),
            "passing_cells": passing,
            "locked_candidate": locked,
        },
        "held_out_accessed": held_out_accessed,
        "held_out_confirmation": {
            "summary": held_summary,
            "exclusions": dict(sorted(held_exclusions.items())),
            "passes_all_gates": held_pass,
        } if held_out_accessed else None,
        "decision": decision,
        "decision_reason": reason,
        "baseline_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
        "live_order_authorized": False,
    }


def main() -> None:
    if REPORT_PATH.exists():
        raise SystemExit("immutable OOS report already exists")
    report = build_report()
    temporary = REPORT_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    temporary.replace(REPORT_PATH)
    print(json.dumps({
        "decision": report["decision"],
        "reason": report["decision_reason"],
        "locked_candidate": report["development_oos"]["locked_candidate"],
        "held_out_accessed": report["held_out_accessed"],
    }, indent=2))


if __name__ == "__main__":
    main()
