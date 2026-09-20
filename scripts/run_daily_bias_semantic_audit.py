"""Audit the causal meaning and staleness of the EXP-0016 Daily bias label."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean, median

from cli.main import load_candles
from core.domain import SignalSide, trade_signal_id
from data.aggregation import TimeframeAggregator
from engine.strategy import HTFSwingStrategyEngine
from engine.structure import StructureBreakDetector, SwingDetector
from scripts.run_htf_causal_outcome_replay import metrics
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def break_signature(item):
    if item is None:
        return None
    return (
        item.direction.value,
        item.break_type.value,
        item.confirmed_at,
        item.broken_swing.swing_type.value,
        item.broken_swing.price,
        item.broken_swing.confirmed_at,
    )


def latest_break(candles, as_of):
    prefix = [item for item in candles if item.available_at <= as_of]
    swings = SwingDetector().detect_swings(prefix)
    breaks = StructureBreakDetector().detect_breaks(prefix, swings)
    return max(breaks, key=lambda item: item.confirmed_at) if breaks else None


def age_bin(days, fresh, aging):
    if days is None:
        return "NO_DAILY_BREAK"
    if days <= fresh:
        return "FRESH_0_7D"
    if days <= aging:
        return "AGING_8_30D"
    return "STALE_OVER_30D"


def markdown(payload):
    summary = payload["summary"]
    bins = "\n".join(f"- `{name}`: {count}" for name, count in payload["age_bins"].items())
    return f"""# EXP-0017 - Daily Bias Semantic Audit

Status: **{payload['status']}**

## Correctness

- Audited candidates: {summary['candidates']}
- Label/provenance mismatches: {summary['label_mismatches']}
- Prefix-invariance failures: {summary['prefix_failures']}
- Context changed between sweep and entry: {summary['context_changed_before_entry']}

## Staleness

- Median break age at sweep: {summary['median_break_age_days']:.2f} days
- Mean break age at sweep: {summary['mean_break_age_days']:.2f} days
- Stale fraction over 30 days: {summary['stale_fraction']:.2%}

{bins}

## Outcome warning

- Sweep-time aligned closed trades: {payload['outcome_segments']['sweep_aligned']['closed_trades']}
- Sweep-time aligned expectancy: {payload['outcome_segments']['sweep_aligned']['net_expectancy_r']:.4f}R
- Entry-time aligned closed trades: {payload['outcome_segments']['entry_aligned']['closed_trades']}
- Entry-time aligned expectancy: {payload['outcome_segments']['entry_aligned']['net_expectancy_r']:.4f}R

## Decision

{payload['decision']}

This audit verifies meaning and causality. Outcome segments are diagnostic and
must not be converted into an inverted production filter on the same history.
"""


def run(root: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data_manifest_path = root / manifest["datasets_manifest"]
    data_manifest = json.loads(data_manifest_path.read_text(encoding="utf-8"))
    outcomes_path = root / manifest["outcomes_report"]
    outcomes = json.loads(outcomes_path.read_text(encoding="utf-8"))
    outcomes_by_id = {item["signal_id"]: item for item in outcomes["trade_ledger"]}
    policy = manifest["staleness_policy_for_diagnosis"]
    aggregator = TimeframeAggregator()
    rows = []
    label_mismatches = 0
    prefix_failures = 0
    context_changed = 0

    for symbol in data_manifest["universe_selection"]["symbols"]:
        dataset = data_manifest["datasets"][symbol]
        path = root / dataset["path"]
        if sha256(path) != dataset["sha256"]:
            raise ValueError(f"dataset hash differs from registration: {symbol}")
        hourly = load_candles(path, symbol=symbol, timeframe="1h")
        daily = aggregator.aggregate_candles(hourly, "1d")
        four_hour = aggregator.aggregate_candles(hourly, "4h")
        engine = HTFSwingStrategyEngine(
            min_rr=1.5,
            min_displacement_body_fraction=0.6,
            min_break_extension_fraction=0.1,
            max_mss_delay=timedelta(hours=24),
            max_entry_delay=timedelta(hours=48),
            daily_context_is_hard_gate=False,
            policy_version="htf-exp0017-audit-v1",
        )
        signals = engine.generate_signals(daily, four_hour, hourly)
        signals_by_id = {trade_signal_id(item): item for item in signals}
        provenance_by_id = {item.signal_id: item for item in engine.last_signal_provenance}
        if set(signals_by_id) != set(provenance_by_id):
            raise RuntimeError(f"signal/provenance identity mismatch: {symbol}")
        for signal_id, signal in signals_by_id.items():
            provenance = provenance_by_id[signal_id]
            side_direction = "BULLISH" if signal.side is SignalSide.BUY else "BEARISH"
            expected_label = (
                provenance.daily_direction_at_sweep is not None
                and provenance.daily_direction_at_sweep.value == side_direction
            )
            label_match = signal.htf_trend_aligned == expected_label
            label_mismatches += not label_match
            prefix_sweep = latest_break(daily, provenance.sweep_confirmed_at)
            prefix_entry = latest_break(daily, provenance.entry_created_at)
            sweep_recorded = (
                None if provenance.daily_direction_at_sweep is None else (
                    provenance.daily_direction_at_sweep.value,
                    provenance.daily_break_type_at_sweep.value,
                    provenance.daily_break_confirmed_at_sweep,
                )
            )
            entry_recorded = (
                None if provenance.daily_direction_at_entry is None else (
                    provenance.daily_direction_at_entry.value,
                    provenance.daily_break_type_at_entry.value,
                    provenance.daily_break_confirmed_at_entry,
                )
            )
            sweep_prefix_core = (
                None if prefix_sweep is None else (
                    prefix_sweep.direction.value,
                    prefix_sweep.break_type.value,
                    prefix_sweep.confirmed_at,
                )
            )
            entry_prefix_core = (
                None if prefix_entry is None else (
                    prefix_entry.direction.value,
                    prefix_entry.break_type.value,
                    prefix_entry.confirmed_at,
                )
            )
            prefix_ok = sweep_recorded == sweep_prefix_core and entry_recorded == entry_prefix_core
            prefix_failures += not prefix_ok
            changed = sweep_recorded != entry_recorded
            context_changed += changed
            age_days = (
                (provenance.sweep_confirmed_at - provenance.daily_break_confirmed_at_sweep).total_seconds() / 86400
                if provenance.daily_break_confirmed_at_sweep else None
            )
            outcome = outcomes_by_id.get(signal_id)
            rows.append({
                "signal_id": signal_id,
                "symbol": symbol,
                "side": signal.side.value,
                "sweep_confirmed_at": provenance.sweep_confirmed_at.isoformat(),
                "entry_created_at": provenance.entry_created_at.isoformat(),
                "daily_direction_at_sweep": provenance.daily_direction_at_sweep.value if provenance.daily_direction_at_sweep else None,
                "daily_break_type_at_sweep": provenance.daily_break_type_at_sweep.value if provenance.daily_break_type_at_sweep else None,
                "daily_break_age_days_at_sweep": age_days,
                "age_bin": age_bin(age_days, policy["fresh_days_inclusive"], policy["aging_days_inclusive"]),
                "daily_direction_at_entry": provenance.daily_direction_at_entry.value if provenance.daily_direction_at_entry else None,
                "context_changed_before_entry": changed,
                "label_matches_provenance": label_match,
                "prefix_invariant": prefix_ok,
                "cost_approved_outcome_present": outcome is not None,
                "outcome": outcome["outcome"] if outcome else None,
                "net_r": outcome["net_r"] if outcome else None,
                "aligned_at_entry": provenance.daily_trend_aligned_at_entry,
            })

    ages = [item["daily_break_age_days_at_sweep"] for item in rows if item["daily_break_age_days_at_sweep"] is not None]
    bins = Counter(item["age_bin"] for item in rows)
    stale_fraction = bins["STALE_OVER_30D"] / len(rows) if rows else 0.0
    outcome_rows = [item for item in rows if item["net_r"] is not None]

    def outcome_contract(item):
        # metrics needs attribute access; the realized values are sufficient here.
        class Row:
            pass
        row = Row()
        row.net_r = item["net_r"]
        row.gross_r = item["net_r"] + outcomes_by_id[item["signal_id"]]["fees_r"]
        row.fees_r = outcomes_by_id[item["signal_id"]]["fees_r"]
        row.closed_at = datetime.fromisoformat(outcomes_by_id[item["signal_id"]]["closed_at"])
        row.signal_id = item["signal_id"]
        return row

    sweep_aligned = [outcome_contract(item) for item in outcome_rows if signals_label(item)]
    entry_aligned = [outcome_contract(item) for item in outcome_rows if item["aligned_at_entry"]]
    if label_mismatches or prefix_failures:
        status = "IMPLEMENTATION_FAULT"
        decision = "The Daily label failed correctness/causality checks. Repair the implementation before any strategy ablation."
    elif stale_fraction > policy["maximum_stale_fraction"]:
        status = "SEMANTIC_DEFINITION_REJECTED"
        decision = "The implementation is causal, but latest-break Daily bias is too stale for quality scoring. Replace it with an explicitly stateful, freshness-aware Daily context in a new registered experiment."
    else:
        status = "SEMANTICS_VERIFIED"
        decision = "The label is causal and sufficiently fresh, but its adverse outcome remains unvalidated. Keep it descriptive and proceed to entry-path MFE/MAE audit."
    return {
        "experiment_id": manifest["experiment_id"],
        "status": status,
        "generated_at": datetime.now().astimezone().isoformat(),
        "summary": {
            "candidates": len(rows),
            "label_mismatches": label_mismatches,
            "prefix_failures": prefix_failures,
            "context_changed_before_entry": context_changed,
            "median_break_age_days": median(ages) if ages else 0.0,
            "mean_break_age_days": mean(ages) if ages else 0.0,
            "stale_fraction": stale_fraction,
        },
        "age_bins": dict(sorted(bins.items())),
        "break_types": dict(sorted(Counter(item["daily_break_type_at_sweep"] or "NONE" for item in rows).items())),
        "outcome_segments": {
            "sweep_aligned": metrics(sweep_aligned),
            "entry_aligned": metrics(entry_aligned),
        },
        "decision": decision,
        "audit_rows": rows,
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "manifest_sha256": sha256(manifest_path),
            "data_manifest_sha256": sha256(data_manifest_path),
            "outcomes_report_sha256": sha256(outcomes_path),
        },
    }


def signals_label(item):
    direction = item["daily_direction_at_sweep"]
    return direction == ("BULLISH" if item["side"] == "BUY" else "BEARISH")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0017-daily-bias-semantic-audit/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps({key: value for key, value in payload.items() if key != "audit_rows"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
