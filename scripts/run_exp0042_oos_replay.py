"""Sealed-but-not-yet-authorized EXP-0042 OOS replay implementation.

Importing this module is safe for synthetic tests.  Real registered paths are
opened only by ``build_report``/``main``.  Do not invoke ``main`` until the
implementation manifest is committed and pushed.  The report is write-once.
"""

from __future__ import annotations

from collections import Counter
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import argparse
import json
from pathlib import Path
import subprocess
from typing import Any, Callable, Iterable

from cli.main import load_candles
from core.domain import FVGType, MarketTrend, SwingType
from data.aggregation import TimeframeAggregator
from engine.imbalance import FVGDetector
from engine.structure import StructureBreakDetector, SwingDetector
from scripts.exp0042_causal_semantics import (
    TouchFact,
    daily_thesis_invalidated,
    first_touch,
    next_h1_entry,
    owning_daily_break,
    redisplacement_confirmation,
    structural_invalidation,
)

try:
    from scripts.run_exp0040_oos_replay import (
        FundingEvent,
        Execution,
        Exit,
        ReplayPlan,
        cluster_bootstrap,
        effective_sample_size,
        execute_next_open,
        funding_cashflow,
        load_funding,
        net_r,
        raw_exit,
        sha256,
        summarize,
    )
except ModuleNotFoundError:  # Direct ``python scripts/...`` execution.
    from run_exp0040_oos_replay import (
        FundingEvent,
        Execution,
        Exit,
        ReplayPlan,
        cluster_bootstrap,
        effective_sample_size,
        execute_next_open,
        funding_cashflow,
        load_funding,
        net_r,
        raw_exit,
        sha256,
        summarize,
    )


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0042-d1-fvg-rebalance-charter"
PROTOCOL_PATH = DIRECTORY / "oos_protocol_v1.json"
SEMANTICS_PATH = DIRECTORY / "causal_semantics_v1.json"
CONTRACT_PATH = DIRECTORY / "cohort_100_blind_contract_v1.json"
BLIND_REPORT_PATH = DIRECTORY / "cohort_100_blind_report_v1.json"
IMPLEMENTATION_PATH = DIRECTORY / "oos_replay_implementation_v1.json"
REPORT_PATH = DIRECTORY / "oos_replay_report_v1.json"
SOURCE_MANIFEST_PATH = ROOT / "experiments/EXP-0022C-capacity-gated-forward-100/manifest.json"
FUNDING_MANIFEST_PATH = ROOT / "experiments/EXP-0040-mi01-mechanism-identity-charter/funding_cohort_manifest_v1.json"


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value))


def validate_preoutcome_seal() -> None:
    seal = json.loads(IMPLEMENTATION_PATH.read_text(encoding="utf-8"))
    for name, item in seal["source_pins"].items():
        path = ROOT / item["path"]
        if not path.is_file() or sha256(path) != item["sha256"]:
            raise RuntimeError(f"pre-outcome seal mismatch: {name}")
    if REPORT_PATH.exists():
        raise RuntimeError("write-once EXP-0042 outcome report already exists")


def _market(hourly):
    aggregator = TimeframeAggregator()
    daily = aggregator.aggregate_candles(hourly, "1d")
    four_hour = aggregator.aggregate_candles(hourly, "4h")
    detector = SwingDetector(left_bars=2, right_bars=2)
    breaker = StructureBreakDetector()
    daily_swings = detector.detect_swings(daily)
    daily_breaks = breaker.detect_breaks(daily, daily_swings, resolve_overlaps=True)
    h4_swings = detector.detect_swings(four_hour)
    gaps = FVGDetector().detect_fvgs(daily)
    return daily, four_hour, daily_swings, daily_breaks, h4_swings, gaps


def _plan_from_touch(
    gap, owner, touch, *, daily, four_hour, daily_swings, daily_breaks,
    h4_swings, hourly, family: str,
) -> ReplayPlan | None:
    as_of = hourly[-1].available_at
    if touch is None or touch.depth != "PARTIAL":
        return None
    if daily_thesis_invalidated(gap, owner, daily, daily_breaks, as_of=touch.candle.available_at):
        return None
    confirmation = redisplacement_confirmation(
        gap, touch, four_hour, h4_swings, as_of=as_of
    )
    if confirmation is None or daily_thesis_invalidated(
        gap, owner, daily, daily_breaks, as_of=confirmation.available_at
    ):
        return None
    invalidation = structural_invalidation(
        gap, touch, confirmation, four_hour
    )
    entry = next_h1_entry(
        gap, confirmation, invalidation, daily_swings, hourly, as_of=as_of
    )
    if entry is None or entry.lifecycle != "EXECUTABLE_REFERENCE":
        return None
    side = "BUY" if gap.fvg_type is FVGType.BULLISH else "SELL"
    return ReplayPlan(
        f"{family}:{gap.symbol}:{gap.created_at.isoformat()}",
        gap.symbol,
        side,
        confirmation.available_at,
        _decimal(entry.entry),
        _decimal(entry.invalidation),
        _decimal(entry.destination),
    )


def build_primary_plans(hourly) -> list[ReplayPlan]:
    daily, four_hour, daily_swings, daily_breaks, h4_swings, gaps = _market(hourly)
    as_of = hourly[-1].available_at
    plans = []
    for gap in gaps:
        owner = owning_daily_break(gap, daily_breaks)
        if owner is None:
            continue
        touch = first_touch(gap, four_hour, as_of=as_of)
        plan = _plan_from_touch(
            gap, owner, touch, daily=daily, four_hour=four_hour,
            daily_swings=daily_swings, daily_breaks=daily_breaks,
            h4_swings=h4_swings, hourly=hourly, family="PRIMARY",
        )
        if plan is not None:
            plans.append(plan)
    return plans


def _touch_from_bar(gap, bar) -> TouchFact | None:
    if gap.fvg_type is FVGType.BULLISH and bar.low <= gap.top_price:
        return TouchFact(bar, "FULL" if bar.low <= gap.bottom_price else "PARTIAL")
    if gap.fvg_type is FVGType.BEARISH and bar.high >= gap.bottom_price:
        return TouchFact(bar, "FULL" if bar.high >= gap.top_price else "PARTIAL")
    return None


def build_stale_second_touch_controls(hourly) -> list[ReplayPlan]:
    daily, four_hour, daily_swings, daily_breaks, h4_swings, gaps = _market(hourly)
    as_of = hourly[-1].available_at
    controls = []
    for gap in gaps:
        owner = owning_daily_break(gap, daily_breaks)
        first = first_touch(gap, four_hour, as_of=as_of)
        if owner is None or first is None or first.depth != "PARTIAL":
            continue
        primary = _plan_from_touch(
            gap, owner, first, daily=daily, four_hour=four_hour,
            daily_swings=daily_swings, daily_breaks=daily_breaks,
            h4_swings=h4_swings, hourly=hourly, family="PRIMARY",
        )
        if primary is None:
            continue
        # The primary lifecycle becomes terminal when its entry H1 bar closes.
        terminal_at = primary.confirmation_at + timedelta(hours=1)
        later = sorted(
            (bar for bar in four_hour if bar.event_time >= terminal_at),
            key=lambda item: (item.available_at, item.event_time),
        )
        second = next(
            (fact for bar in later if (fact := _touch_from_bar(gap, bar)) is not None),
            None,
        )
        plan = _plan_from_touch(
            gap, owner, second, daily=daily, four_hour=four_hour,
            daily_swings=daily_swings, daily_breaks=daily_breaks,
            h4_swings=h4_swings, hourly=hourly, family="STALE_SECOND_TOUCH",
        )
        if plan is not None:
            controls.append(plan)
    return controls


def match_no_fvg_controls(
    primary: Iterable[ReplayPlan], pool: Iterable[ReplayPlan]
) -> list[ReplayPlan]:
    """Match only strictly earlier same-quarter events, without replacement."""
    available = list(pool)
    used: set[str] = set()
    matches = []
    for item in sorted(primary, key=lambda plan: plan.confirmation_at):
        quarter = (item.confirmation_at.year, (item.confirmation_at.month - 1) // 3)
        eligible = [
            candidate for candidate in available
            if candidate.opportunity_id not in used
            and candidate.symbol == item.symbol
            and candidate.side == item.side
            and candidate.confirmation_at < item.confirmation_at
            and (candidate.confirmation_at.year, (candidate.confirmation_at.month - 1) // 3) == quarter
        ]
        if not eligible:
            continue
        selected = max(eligible, key=lambda plan: plan.confirmation_at)
        used.add(selected.opportunity_id)
        matches.append(selected)
    return matches


def _fvg_touch_times(gaps, daily_breaks, four_hour):
    """Index causal gap touches once; avoid a gap×bar scan per candidate bar."""
    indexed = {MarketTrend.BULLISH: [], MarketTrend.BEARISH: []}
    for gap in gaps:
        owner = owning_daily_break(gap, daily_breaks)
        if owner is None:
            continue
        indexed[owner.direction].extend(
            prior.event_time
            for prior in four_hour
            if prior.event_time >= gap.created_at
            and _touch_from_bar(gap, prior) is not None
        )
    return {direction: sorted(set(values)) for direction, values in indexed.items()}


def _has_touch_in_prior_day(indexed, direction, event_time) -> bool:
    values = indexed[direction]
    start = event_time - timedelta(hours=24)
    return bisect_left(values, start) < bisect_right(values, event_time)


def build_no_fvg_pool(hourly) -> list[ReplayPlan]:
    daily, four_hour, daily_swings, daily_breaks, h4_swings, gaps = _market(hourly)
    as_of = hourly[-1].available_at
    touch_times = _fvg_touch_times(gaps, daily_breaks, four_hour)
    pool = []
    for bar in four_hour:
        owners = [item for item in daily_breaks if item.confirmed_at <= bar.event_time]
        if not owners:
            continue
        owner = max(owners, key=lambda item: item.confirmed_at)
        direction = owner.direction
        wanted = SwingType.SWING_HIGH if direction is MarketTrend.BULLISH else SwingType.SWING_LOW
        known = [
            item for item in h4_swings
            if item.swing_type is wanted
            and item.event_time >= owner.confirmed_at
            and item.confirmed_at <= bar.event_time
        ]
        if not known:
            continue
        level = max(known, key=lambda item: (item.bar_index, item.event_time)).price
        displaced = (
            bar.close > bar.open and bar.close > level
            if direction is MarketTrend.BULLISH
            else bar.close < bar.open and bar.close < level
        )
        if not displaced or _has_touch_in_prior_day(
            touch_times, direction, bar.event_time
        ):
            continue
        next_bars = [
            item for item in hourly
            if item.event_time == bar.available_at
            and item.available_at == bar.available_at + timedelta(hours=1)
            and item.available_at <= as_of
        ]
        if len(next_bars) != 1:
            continue
        entry = next_bars[0].open
        wanted_daily = SwingType.SWING_HIGH if direction is MarketTrend.BULLISH else SwingType.SWING_LOW
        destinations = [
            item for item in daily_swings
            if item.swing_type is wanted_daily
            and item.confirmed_at <= bar.available_at
            and ((direction is MarketTrend.BULLISH and item.price > entry) or (direction is MarketTrend.BEARISH and item.price < entry))
        ]
        if not destinations:
            continue
        destination = min((item.price for item in destinations), key=lambda value: abs(value - entry))
        stop = bar.low if direction is MarketTrend.BULLISH else bar.high
        valid = stop < entry < destination if direction is MarketTrend.BULLISH else destination < entry < stop
        if not valid:
            continue
        side = "BUY" if direction is MarketTrend.BULLISH else "SELL"
        pool.append(ReplayPlan(
            f"NO_DAILY_FVG:{bar.symbol}:{bar.available_at.isoformat()}",
            bar.symbol, side, bar.available_at, _decimal(entry),
            _decimal(stop), _decimal(destination),
        ))
    return pool


def replay_plans(
    plans: Iterable[ReplayPlan], bars, funding: tuple[FundingEvent, ...], *,
    start: datetime, end: datetime, commission: Decimal, slippage: Decimal,
    maximum_holding_hours: int,
) -> tuple[list[dict[str, Any]], Counter]:
    records, exclusions = [], Counter()
    for plan in plans:
        if not start <= plan.confirmation_at < end:
            continue
        execution, reason = execute_next_open(plan, tuple(bars), slippage=slippage)
        if execution is None:
            exclusions[reason or "UNKNOWN"] += 1
            continue
        exit_ = raw_exit(
            plan, execution, tuple(bars),
            maximum_holding_hours=maximum_holding_hours,
        )
        if exit_ is None:
            exclusions["DATA_UNAVAILABLE"] += 1
            continue
        records.append({
            "opportunity_id": plan.opportunity_id,
            "symbol": plan.symbol,
            "entry_at": execution.entry_at.isoformat(),
            "exit_at": exit_.available_at.isoformat(),
            "exit_reason": exit_.reason,
            **{
                f"net_r_{multiplier}x": float(net_r(
                    plan, execution, exit_, funding,
                    multiplier=multiplier, commission=commission,
                    slippage=slippage,
                ))
                for multiplier in (1, 2, 3)
            },
        })
    return records, exclusions


def passes_gates(summary: dict[str, Any], gates: dict[str, Any], *, held_out=False) -> bool:
    pf = summary["profit_factor_2x"]
    pf_value = float("inf") if pf == "INF" else (pf or 0.0)
    mean_3x = summary["mean_net_r_3x"]
    return all((
        summary["trade_count"] >= gates["minimum_distinct_executed_opportunities"],
        summary["effective_sample_size"] >= gates["minimum_effective_sample_size"],
        summary["symbol_count"] >= gates["minimum_symbol_count"],
        (summary["maximum_single_symbol_share"] if summary["maximum_single_symbol_share"] is not None else float("inf")) <= float(gates["maximum_single_symbol_share"]),
        (summary["mean_net_r_2x_lower_95"] if summary["mean_net_r_2x_lower_95"] is not None else float("-inf")) > 0,
        pf_value > 1,
        summary["max_drawdown_2x_r"] <= float(gates["max_drawdown_2x_r_lte"]),
        mean_3x is not None and (mean_3x >= 0 if held_out else mean_3x > 0),
    ))


def _adequate(summary, gates) -> bool:
    return (
        summary["trade_count"] >= gates["minimum_distinct_executed_opportunities"]
        and summary["effective_sample_size"] >= gates["minimum_effective_sample_size"]
    )


def _partition_symbols(source):
    ordered = source["selection"]["symbols_in_registration_rank_order"]
    development = [symbol for rank, symbol in enumerate(ordered, 1) if rank % 5 != 0]
    held_out = [symbol for rank, symbol in enumerate(ordered, 1) if rank % 5 == 0]
    return development, held_out


def build_report(
    *, partition_loader: Callable[..., tuple[dict[str, list[dict[str, Any]]], dict[str, Counter]]] | None = None
) -> dict[str, Any]:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    source = json.loads(SOURCE_MANIFEST_PATH.read_text(encoding="utf-8"))
    funding_manifest = json.loads(FUNDING_MANIFEST_PATH.read_text(encoding="utf-8"))
    development, held_out = _partition_symbols(source)
    commission = _decimal(protocol["cost_model"]["commission_fraction_per_fill"])
    slippage = _decimal(protocol["cost_model"]["adverse_slippage_fraction_per_fill"])
    maximum_holding = protocol["windows"]["maximum_holding_hours"]
    end = parse_time(protocol["windows"]["development_oos_entry_end_utc_exclusive"])

    def load_partition(symbols: Iterable[str], start: datetime):
        records = {"PRIMARY": [], "STALE_SECOND_TOUCH": [], "NO_DAILY_FVG": []}
        exclusions = {key: Counter() for key in records}
        for symbol in symbols:
            price_meta = source["datasets"][symbol]
            funding_meta = funding_manifest["datasets"][symbol]
            price_path, funding_path = ROOT / price_meta["path"], ROOT / funding_meta["path"]
            if sha256(price_path) != price_meta["sha256"] or sha256(funding_path) != funding_meta["sha256"]:
                raise RuntimeError(f"input hash mismatch: {symbol}")
            bars = tuple(load_candles(price_path, symbol=symbol, timeframe="1h"))
            funding = load_funding(funding_path)
            primary = build_primary_plans(bars)
            stale = build_stale_second_touch_controls(bars)
            no_fvg = match_no_fvg_controls(primary, build_no_fvg_pool(bars))
            for family, plans in (("PRIMARY", primary), ("STALE_SECOND_TOUCH", stale), ("NO_DAILY_FVG", no_fvg)):
                rows, rejected = replay_plans(
                    plans, bars, funding, start=start, end=end,
                    commission=commission, slippage=slippage,
                    maximum_holding_hours=maximum_holding,
                )
                records[family].extend(rows)
                exclusions[family].update(rejected)
        return records, exclusions

    loader = partition_loader or load_partition
    replicates = protocol["metrics_and_uncertainty"]["bootstrap_replicates"]
    dev_records, dev_exclusions = loader(
        development, parse_time(protocol["windows"]["development_oos_start_utc"])
    )
    dev_summary = summarize(
        dev_records["PRIMARY"], replicates=replicates,
        seed=protocol["metrics_and_uncertainty"]["development_bootstrap_seed"],
    )
    dev_pass = passes_gates(dev_summary, protocol["gates"]["development"])
    held_payload = None
    if dev_pass:
        held_records, held_exclusions = loader(
            held_out, parse_time(protocol["windows"]["held_out_entry_start_utc"])
        )
        held_summary = summarize(
            held_records["PRIMARY"], replicates=replicates,
            seed=protocol["metrics_and_uncertainty"]["held_out_bootstrap_seed"],
        )
        held_pass = passes_gates(
            held_summary, protocol["gates"]["held_out"], held_out=True
        )
        held_payload = {
            "primary_summary": held_summary,
            "control_summaries": {
                key: summarize(value, replicates=replicates, seed=protocol["metrics_and_uncertainty"]["held_out_bootstrap_seed"])
                for key, value in held_records.items() if key != "PRIMARY"
            },
            "exclusions": {key: dict(sorted(value.items())) for key, value in held_exclusions.items()},
            "passes_all_gates": held_pass,
        }
        decision = "ACCEPT_FOR_ISOLATED_FORWARD_SHADOW" if held_pass else (
            "REJECT" if _adequate(held_summary, protocol["gates"]["held_out"]) else "INCONCLUSIVE"
        )
    else:
        decision = "REJECT" if _adequate(dev_summary, protocol["gates"]["development"]) else "INCONCLUSIVE"
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0042",
        "status": "OOS_REPLAY_COMPLETE",
        "authority": "OFFLINE_OOS_REPLAY_ONLY",
        "run_at": datetime.now(timezone.utc).isoformat(),
        "code_revision": subprocess.check_output(
            ["git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD"],
            cwd=ROOT, text=True,
        ).strip(),
        "source_sha256": sha256(Path(__file__)),
        "input_hashes": {
            "protocol": sha256(PROTOCOL_PATH),
            "semantics": sha256(SEMANTICS_PATH),
            "blind_contract": sha256(CONTRACT_PATH),
            "blind_report": sha256(BLIND_REPORT_PATH),
            "source_manifest": sha256(SOURCE_MANIFEST_PATH),
            "funding_manifest": sha256(FUNDING_MANIFEST_PATH),
        },
        "development_oos": {
            "primary_summary": dev_summary,
            "control_summaries": {
                key: summarize(value, replicates=replicates, seed=protocol["metrics_and_uncertainty"]["development_bootstrap_seed"])
                for key, value in dev_records.items() if key != "PRIMARY"
            },
            "exclusions": {key: dict(sorted(value.items())) for key, value in dev_exclusions.items()},
            "passes_all_gates": dev_pass,
        },
        "held_out_accessed": dev_pass,
        "held_out_confirmation": held_payload,
        "decision": decision,
        "baseline_changed": False,
        "forward_shadow_changed": False,
        "production_authorized": False,
        "live_order_authorized": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute-frozen-replay", action="store_true")
    args = parser.parse_args()
    if not args.execute_frozen_replay:
        raise SystemExit("explicit --execute-frozen-replay acknowledgement required")
    validate_preoutcome_seal()
    if subprocess.check_output(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "status", "--porcelain"],
        cwd=ROOT, text=True,
    ).strip():
        raise SystemExit("frozen replay requires a clean committed worktree")
    report = build_report()
    temporary = REPORT_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(REPORT_PATH)
    print(json.dumps({"decision": report["decision"], "held_out_accessed": report["held_out_accessed"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
