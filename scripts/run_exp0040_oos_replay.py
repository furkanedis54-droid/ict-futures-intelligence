"""Execute the single frozen EXP-0040 OOS replay.

This module may be imported and tested with synthetic fixtures.  Do not invoke
``main`` against registered data until the implementation contract has been
validated, committed, and pushed.  The output path is write-once and held-out
files are not loaded unless development clears every frozen gate.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
from typing import Any, Callable, Iterable

from cli.main import load_candles
from core.domain import Candlestick
from scripts.run_exp0040_blind_feasibility import annotate_symbol


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0040-mi01-mechanism-identity-charter"
PROTOCOL_PATH = DIRECTORY / "oos_protocol_v2.json"
CONTRACT_PATH = DIRECTORY / "cohort_100_blind_contract_v1.json"
SEMANTICS_PATH = DIRECTORY / "causal_semantics_v1.json"
FUNDING_MANIFEST_PATH = DIRECTORY / "funding_cohort_manifest_v1.json"
SOURCE_MANIFEST_PATH = ROOT / "experiments/EXP-0022C-capacity-gated-forward-100/manifest.json"
REPORT_PATH = DIRECTORY / "oos_replay_report_v1.json"
IMPLEMENTATION_PATH = DIRECTORY / "oos_replay_implementation_v1.json"


@dataclass(frozen=True, slots=True)
class ReplayPlan:
    opportunity_id: str
    symbol: str
    side: str
    confirmation_at: datetime
    entry_reference: Decimal
    stop_loss: Decimal
    take_profit: Decimal


@dataclass(frozen=True, slots=True)
class FundingEvent:
    funding_time: datetime
    funding_rate: Decimal
    mark_price: Decimal


@dataclass(frozen=True, slots=True)
class Execution:
    entry_at: datetime
    entry_open: Decimal
    entry_price_1x: Decimal


@dataclass(frozen=True, slots=True)
class Exit:
    reason: str
    price: Decimal
    event_time: datetime
    available_at: datetime


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_preoutcome_seal() -> None:
    contract = json.loads(IMPLEMENTATION_PATH.read_text(encoding="utf-8"))
    for name, item in contract["source_pins"].items():
        path = ROOT / item["path"]
        if not path.is_file() or sha256(path) != item["sha256"]:
            raise RuntimeError(f"pre-outcome seal mismatch: {name}")


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _decimal(value: Any) -> Decimal:
    return Decimal(str(value))


def execute_next_open(
    plan: ReplayPlan,
    bars: tuple[Candlestick, ...],
    *,
    slippage: Decimal,
    minimum_live_rr: Decimal = Decimal("1.5"),
) -> tuple[Execution | None, str | None]:
    """Apply next-contiguous-H1-open entry and the frozen execution vetoes."""
    expected_event = plan.confirmation_at
    candidates = [bar for bar in bars if bar.event_time >= expected_event]
    if not candidates or candidates[0].event_time != expected_event:
        return None, "DATA_UNAVAILABLE"
    bar = candidates[0]
    raw = _decimal(bar.open)
    if plan.side == "BUY":
        if raw <= plan.stop_loss or raw >= plan.take_profit:
            return None, "MISSED_NOT_EXECUTED"
        filled = raw * (Decimal("1") + slippage)
        live_rr = (plan.take_profit - filled) / (filled - plan.stop_loss)
    else:
        if raw >= plan.stop_loss or raw <= plan.take_profit:
            return None, "MISSED_NOT_EXECUTED"
        filled = raw * (Decimal("1") - slippage)
        live_rr = (filled - plan.take_profit) / (plan.stop_loss - filled)
    if live_rr < minimum_live_rr:
        return None, "EXECUTION_RR_VETO"
    return Execution(bar.event_time, raw, filled), None


def raw_exit(
    plan: ReplayPlan,
    execution: Execution,
    bars: tuple[Candlestick, ...],
    *,
    maximum_holding_hours: int = 720,
) -> Exit | None:
    deadline = execution.entry_at + timedelta(hours=maximum_holding_hours)
    path = [bar for bar in bars if execution.entry_at <= bar.event_time and bar.available_at <= deadline]
    if not path or path[0].event_time != execution.entry_at:
        return None
    expected = execution.entry_at
    for bar in path:
        if bar.event_time != expected:
            return None
        expected += timedelta(hours=1)
        opened = _decimal(bar.open)
        if plan.side == "BUY":
            if _decimal(bar.low) <= plan.stop_loss:
                return Exit("STOP", min(opened, plan.stop_loss), bar.event_time, bar.available_at)
            if _decimal(bar.high) >= plan.take_profit:
                return Exit("TARGET", plan.take_profit, bar.event_time, bar.available_at)
        else:
            if _decimal(bar.high) >= plan.stop_loss:
                return Exit("STOP", max(opened, plan.stop_loss), bar.event_time, bar.available_at)
            if _decimal(bar.low) <= plan.take_profit:
                return Exit("TARGET", plan.take_profit, bar.event_time, bar.available_at)
    if path[-1].available_at != deadline:
        return None
    final = path[-1]
    return Exit("TIME", _decimal(final.close), final.event_time, final.available_at)


def funding_cashflow(
    side: str, entry_at: datetime, exit_at: datetime,
    events: tuple[FundingEvent, ...], multiplier: int,
) -> Decimal:
    sign = Decimal("-1") if side == "BUY" else Decimal("1")
    total = Decimal("0")
    for event in events:
        if entry_at < event.funding_time <= exit_at:
            cash = sign * event.funding_rate * event.mark_price
            total += cash * multiplier if cash < 0 else cash
    return total


def net_r(
    plan: ReplayPlan, execution: Execution, exit_: Exit,
    funding: tuple[FundingEvent, ...], *, multiplier: int,
    commission: Decimal, slippage: Decimal,
) -> Decimal:
    slip = slippage * multiplier
    fee = commission * multiplier
    if plan.side == "BUY":
        entry = execution.entry_open * (Decimal("1") + slip)
        exit_price = exit_.price * (Decimal("1") - slip)
        gross = exit_price - entry
    else:
        entry = execution.entry_open * (Decimal("1") - slip)
        exit_price = exit_.price * (Decimal("1") + slip)
        gross = entry - exit_price
    risk = abs(execution.entry_open - plan.stop_loss)
    costs = fee * (entry + exit_price)
    funding_value = funding_cashflow(plan.side, execution.entry_at, exit_.available_at, funding, multiplier)
    return (gross - costs + funding_value) / risk


def effective_sample_size(values: list[float]) -> float:
    count = len(values)
    if count < 2:
        return float(count)
    mean = statistics.fmean(values)
    denominator = sum((value - mean) ** 2 for value in values)
    if denominator == 0:
        return float(count)
    rho = sum((values[i] - mean) * (values[i - 1] - mean) for i in range(1, count)) / denominator
    rho = max(-0.99, min(0.99, rho))
    return max(1.0, min(float(count), count * (1 - rho) / (1 + rho)))


def cluster_bootstrap(records: list[dict[str, Any]], *, replicates: int, seed: int) -> tuple[float, float]:
    clusters: dict[str, list[float]] = defaultdict(list)
    for record in records:
        at = parse_time(record["entry_at"])
        year, week, _ = at.isocalendar()
        # UTC week contains all cross-symbol facts, including identical timestamps.
        clusters[f"{year}-W{week:02d}"].append(record["net_r_2x"])
    keys = sorted(clusters)
    if not keys:
        return math.nan, math.nan
    rng = random.Random(seed)
    means = []
    for _ in range(replicates):
        sample = [value for _ in keys for value in clusters[rng.choice(keys)]]
        means.append(statistics.fmean(sample))
    means.sort()
    lower = means[max(0, int(0.05 * len(means)) - 1)]
    p_value = (1 + sum(value <= 0 for value in means)) / (len(means) + 1)
    return lower, p_value


def summarize(records: list[dict[str, Any]], *, replicates: int, seed: int) -> dict[str, Any]:
    ordered = sorted(records, key=lambda row: (row["entry_at"], row["symbol"], row["opportunity_id"]))
    values = [row["net_r_2x"] for row in ordered]
    lower, p_value = cluster_bootstrap(ordered, replicates=replicates, seed=seed)
    equity = peak = drawdown = 0.0
    for value in values:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak - equity)
    gains = sum(value for value in values if value > 0)
    losses = -sum(value for value in values if value < 0)
    counts = Counter(row["symbol"] for row in ordered)
    return {
        "trade_count": len(ordered),
        "symbol_count": len(counts),
        "maximum_single_symbol_share": max(counts.values(), default=0) / len(ordered) if ordered else None,
        "effective_sample_size": round(effective_sample_size(values), 6),
        "mean_net_r_1x": round(statistics.fmean(row["net_r_1x"] for row in ordered), 8) if ordered else None,
        "mean_net_r_2x": round(statistics.fmean(values), 8) if ordered else None,
        "mean_net_r_3x": round(statistics.fmean(row["net_r_3x"] for row in ordered), 8) if ordered else None,
        "median_net_r_2x": round(statistics.median(values), 8) if ordered else None,
        "mean_net_r_2x_lower_95": round(lower, 8) if ordered else None,
        "one_sided_p_value": round(p_value, 8) if ordered else None,
        "profit_factor_2x": round(gains / losses, 8) if losses else ("INF" if gains else None),
        "max_drawdown_2x_r": round(drawdown, 8),
        "exit_reasons": dict(sorted(Counter(row["exit_reason"] for row in ordered).items())),
    }


def passes_gates(summary: dict[str, Any], gates: dict[str, Any], *, held_out: bool = False) -> bool:
    pf = summary["profit_factor_2x"]
    pf_value = math.inf if pf == "INF" else (pf or 0.0)
    mean_3x = summary["mean_net_r_3x"]
    return all((
        summary["trade_count"] >= gates["minimum_distinct_executed_opportunities"],
        summary["effective_sample_size"] >= gates["minimum_effective_sample_size"],
        summary["symbol_count"] >= gates["minimum_symbol_count"],
        (summary["maximum_single_symbol_share"] or math.inf) <= float(gates["maximum_single_symbol_share"]),
        (summary["mean_net_r_2x_lower_95"] if summary["mean_net_r_2x_lower_95"] is not None else -math.inf) > 0,
        pf_value > 1,
        summary["max_drawdown_2x_r"] <= float(gates["max_drawdown_2x_r_lte"]),
        mean_3x is not None and (mean_3x >= 0 if held_out else mean_3x > 0),
    ))


def load_funding(path: Path) -> tuple[FundingEvent, ...]:
    with path.open(newline="", encoding="utf-8") as handle:
        return tuple(FundingEvent(parse_time(row["funding_time"]), _decimal(row["funding_rate"]), _decimal(row["mark_price"])) for row in csv.DictReader(handle))


def replay_symbol(
    symbol: str, bars: tuple[Candlestick, ...], funding: tuple[FundingEvent, ...],
    semantics: dict[str, Any], *, start: datetime, end: datetime,
    commission: Decimal, slippage: Decimal, maximum_holding_hours: int,
) -> tuple[list[dict[str, Any]], Counter]:
    annotated = annotate_symbol(bars, semantics, include_trade_geometry=True)
    records: list[dict[str, Any]] = []
    exclusions: Counter = Counter()
    for index, item in enumerate(annotated["plans"]):
        if item["lifecycle"] != "CONFIRMED" or not start <= item["decided_at"] < end:
            continue
        plan = ReplayPlan(
            f"{symbol}:{item['breakout_confirmed_at'].isoformat()}:{item['side']}:{index}",
            symbol, item["side"], item["decided_at"], _decimal(item["entry_reference"]),
            _decimal(item["stop_loss"]), _decimal(item["take_profit"]),
        )
        execution, reason = execute_next_open(plan, bars, slippage=slippage)
        if execution is None:
            exclusions[reason or "UNKNOWN"] += 1
            continue
        exit_ = raw_exit(plan, execution, bars, maximum_holding_hours=maximum_holding_hours)
        if exit_ is None:
            exclusions["DATA_UNAVAILABLE"] += 1
            continue
        records.append({
            "opportunity_id": plan.opportunity_id, "symbol": symbol,
            "entry_at": execution.entry_at.isoformat(), "exit_at": exit_.available_at.isoformat(),
            "exit_reason": exit_.reason,
            **{f"net_r_{m}x": float(net_r(plan, execution, exit_, funding, multiplier=m, commission=commission, slippage=slippage)) for m in (1, 2, 3)},
        })
    return records, exclusions


def _git_revision() -> str:
    return subprocess.check_output(["git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()


def build_report(*, partition_loader: Callable[..., tuple[list[dict[str, Any]], Counter]] | None = None) -> dict[str, Any]:
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    cohort = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    semantics = json.loads(SEMANTICS_PATH.read_text(encoding="utf-8"))
    source = json.loads(SOURCE_MANIFEST_PATH.read_text(encoding="utf-8"))
    funding_manifest = json.loads(FUNDING_MANIFEST_PATH.read_text(encoding="utf-8"))
    commission = _decimal(protocol["cost_and_uncertainty"]["commission_fraction_per_fill"])
    slippage = _decimal(protocol["cost_and_uncertainty"]["adverse_slippage_fraction_per_fill"])

    def load_partition(symbols: Iterable[str], start: datetime):
        records: list[dict[str, Any]] = []
        exclusions: Counter = Counter()
        for symbol in symbols:
            price_meta, funding_meta = source["datasets"][symbol], funding_manifest["datasets"][symbol]
            price_path, funding_path = ROOT / price_meta["path"], ROOT / funding_meta["path"]
            if sha256(price_path) != price_meta["sha256"] or sha256(funding_path) != funding_meta["sha256"]:
                raise RuntimeError(f"input hash mismatch: {symbol}")
            rows, rejected = replay_symbol(symbol, tuple(load_candles(price_path, symbol=symbol, timeframe="1h")), load_funding(funding_path), semantics, start=start, end=parse_time(protocol["windows"]["development_oos_entry_end_utc_exclusive"]), commission=commission, slippage=slippage, maximum_holding_hours=protocol["windows"]["maximum_holding_hours"])
            records.extend(rows); exclusions.update(rejected)
        return records, exclusions

    loader = partition_loader or load_partition
    dev_records, dev_exclusions = loader(cohort["development_symbols"], parse_time(protocol["windows"]["development_oos_start_utc"]))
    dev_summary = summarize(dev_records, replicates=protocol["cost_and_uncertainty"]["bootstrap_replicates"], seed=protocol["cost_and_uncertainty"]["bootstrap_seed"])
    dev_pass = passes_gates(dev_summary, protocol["unchanged_gates"]["development"])
    held_summary = None; held_exclusions: Counter = Counter(); held_pass = False
    if dev_pass:
        held_records, held_exclusions = loader(cohort["held_out_symbols"], parse_time(protocol["windows"]["held_out_entry_start_utc"]))
        held_summary = summarize(held_records, replicates=protocol["cost_and_uncertainty"]["bootstrap_replicates"], seed=protocol["cost_and_uncertainty"]["bootstrap_seed"] + 1)
        held_pass = passes_gates(held_summary, protocol["unchanged_gates"]["held_out"], held_out=True)
    decision = "ACCEPT_FOR_ISOLATED_FORWARD_SHADOW" if held_pass else ("REJECT" if dev_pass else "INCONCLUSIVE")
    return {
        "schema_version": 1, "experiment_id": "EXP-0040", "status": "OOS_REPLAY_COMPLETE",
        "authority": "OFFLINE_OOS_REPLAY_ONLY", "run_at": datetime.now(timezone.utc).isoformat(),
        "code_revision": _git_revision(), "source_sha256": sha256(Path(__file__)),
        "input_hashes": {"protocol": sha256(PROTOCOL_PATH), "cohort": sha256(CONTRACT_PATH), "semantics": sha256(SEMANTICS_PATH), "source_manifest": sha256(SOURCE_MANIFEST_PATH), "funding_manifest": sha256(FUNDING_MANIFEST_PATH)},
        "development_oos": {"summary": dev_summary, "exclusions": dict(sorted(dev_exclusions.items())), "passes_all_gates": dev_pass},
        "held_out_accessed": dev_pass,
        "held_out_confirmation": {"summary": held_summary, "exclusions": dict(sorted(held_exclusions.items())), "passes_all_gates": held_pass} if dev_pass else None,
        "decision": decision, "baseline_changed": False, "forward_shadow_changed": False,
        "production_authorized": False, "live_order_authorized": False,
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
        cwd=ROOT,
        text=True,
    ).strip():
        raise SystemExit("frozen replay requires a clean committed worktree")
    if REPORT_PATH.exists():
        raise SystemExit("immutable EXP-0040 OOS report already exists")
    report = build_report()
    temporary = REPORT_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(REPORT_PATH)
    print(json.dumps({"decision": report["decision"], "held_out_accessed": report["held_out_accessed"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
