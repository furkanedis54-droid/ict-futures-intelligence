"""Run EXP-0003 without consuming the sealed forward-OOS segment."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from statistics import median

from cli.main import load_candles
from data.aggregation import TimeframeAggregator
from engine.backtest import (
    DeterministicBacktestEngine,
    ExecutionEngine,
    IntrabarPathAuditor,
    PartialExitBacktester,
)
from risk import ExecutionCostFeasibilityGuard


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_value(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ("git", *args), cwd=root, text=True, encoding="utf-8"
    ).strip()


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/core/domain/entry_audit.py",
        "src/engine/backtest/intrabar.py",
        "src/engine/backtest/engine.py",
        "scripts/run_entry_path_audit.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def encode_record(record, cost_decision, coarse_opened_at) -> dict:
    payload = asdict(record)
    payload["outcome"] = record.outcome.value
    payload["path_class"] = record.path_class.value
    for field in ("decision_time", "entry_time", "exit_time"):
        value = payload[field]
        payload[field] = value.isoformat() if value is not None else None
    payload["coarse_15m_opened_at"] = coarse_opened_at.isoformat()
    payload["cost_feasibility"] = {
        "approved": cost_decision.approved,
        "reason_code": cost_decision.reason_code,
        "estimated_stop_cost_r": float(cost_decision.estimated_stop_cost_r),
        "net_reward_r": float(cost_decision.net_reward_r),
        "policy_version": cost_decision.policy_version,
    }
    return payload


def markdown(payload: dict) -> str:
    classes = "\n".join(
        f"| {name} | {count} |"
        for name, count in payload["classification_counts"].items()
    )
    return f"""# EXP-0003 — Entry Path & Structural Stop Audit

Status: **{payload['status']}**

This is a diagnostic audit. It does not authorize an entry, stop, target, or
production-policy change.

## Dataset integrity

- Parent 15m bars reconstructed exactly from 1m: {payload['data_integrity']['parent_15m_exact_matches']}/{payload['data_integrity']['parent_15m_rows']}
- Audited filled signals: {payload['audited_signals']}
- Sealed forward-OOS 15m start: `{payload['sealed_forward_oos']['start']}`
- Reserved 1m rows not consumed: {payload['sealed_forward_oos']['reserved_1m_rows']}

## Path classification

| Class | Count |
| --- | ---: |
{classes}

## Diagnostics

- Same-1m unresolved entry/stop ambiguity: {payload['diagnostics']['same_1m_ambiguities']}
- Fast stops without 0.5R pre-exit MFE: {payload['diagnostics']['fast_stops_no_mfe']}
- Stops after at least 1R pre-exit MFE: {payload['diagnostics']['stops_after_useful_mfe']}
- Structural targets reached: {payload['diagnostics']['structural_targets']}
- Target seen before eventual entry: {payload['diagnostics']['target_seen_before_entry']}
- Median decision-to-entry delay: {payload['diagnostics']['median_minutes_to_entry']:.1f} minutes
- Maximum decision-to-entry delay: {payload['diagnostics']['max_minutes_to_entry']} minutes
- Median MFE: {payload['diagnostics']['median_mfe_r']:.4f}R
- Median MAE: {payload['diagnostics']['median_mae_r']:.4f}R
- Median stop/noise ratio: {payload['diagnostics']['median_stop_to_noise_ratio']:.4f}
- Cost-feasibility vetoes among audited fills: {payload['diagnostics']['cost_infeasible_filled_signals']}

## EXP-0002 survivor re-audit

- Reported OOS survivors replayed: {payload['exp0002_oos_survivor_reaudit']['audited_signals']}
- Same-1m unresolved ambiguity: {payload['exp0002_oos_survivor_reaudit']['same_1m_ambiguities']}
- Fast stops without 0.5R pre-exit MFE: {payload['exp0002_oos_survivor_reaudit']['fast_stops_no_mfe']}
- Stops after at least 1R pre-exit MFE: {payload['exp0002_oos_survivor_reaudit']['stops_after_useful_mfe']}
- Structural targets reached: {payload['exp0002_oos_survivor_reaudit']['structural_targets']}
- Median decision-to-entry delay: {payload['exp0002_oos_survivor_reaudit']['median_minutes_to_entry']:.1f} minutes
- Median MFE: {payload['exp0002_oos_survivor_reaudit']['median_mfe_r']:.4f}R
- Median MAE: {payload['exp0002_oos_survivor_reaudit']['median_mae_r']:.4f}R

## Interpretation

{payload['interpretation']}

## Reproducibility

- Git revision: `{payload['reproducibility']['git_revision']}`
- Dirty working tree: `{payload['reproducibility']['git_dirty']}`
- Implementation hash: `{payload['reproducibility']['implementation_sha256']}`
- 1m dataset hash: `{payload['reproducibility']['intrabar_1m_sha256']}`
"""


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = manifest["dataset"]
    config = manifest["strategy_config"]
    policy = manifest["audit_policy"]
    paths = {
        "parent": root / data["parent_15m_path"],
        "htf": root / data["htf_1h_path"],
        "intrabar": root / data["intrabar_1m_path"],
    }
    expected = {
        "parent": data["parent_15m_sha256"],
        "htf": data["htf_1h_sha256"],
        "intrabar": data["intrabar_1m_sha256"],
    }
    for name, path in paths.items():
        if sha256(path) != expected[name]:
            raise ValueError(f"{name} dataset hash differs from registration")
    parent = load_candles(paths["parent"], symbol=data["symbol"], timeframe="15m")
    htf = load_candles(paths["htf"], symbol=data["symbol"], timeframe="1h")
    all_intrabar = load_candles(
        paths["intrabar"], symbol=data["symbol"], timeframe="1m"
    )
    cutoff = datetime.fromisoformat(
        data["development_cutoff_available_at"].replace("Z", "+00:00")
    )
    forward_start = datetime.fromisoformat(
        data["pristine_forward_oos_15m_start"].replace("Z", "+00:00")
    )
    development_intrabar = [
        candle for candle in all_intrabar if candle.available_at <= cutoff
    ]
    reserved_intrabar = [
        candle for candle in all_intrabar if candle.available_at > cutoff
    ]
    if any(candle.available_at >= forward_start for candle in development_intrabar):
        raise RuntimeError("sealed forward-OOS data entered the development audit")

    reconstructed = TimeframeAggregator().aggregate_candles(
        development_intrabar, "15m"
    )
    reconstructed_by_time = {
        candle.event_time: candle for candle in reconstructed
    }
    exact_matches = 0
    for candle in parent:
        derived = reconstructed_by_time.get(candle.event_time)
        if derived is None or any(
            abs(left - right) > 1e-8
            for left, right in zip(
                (candle.open, candle.high, candle.low, candle.close, candle.volume),
                (derived.open, derived.high, derived.low, derived.close, derived.volume),
            )
        ):
            raise RuntimeError("1m data does not reconstruct the parent 15m stream")
        exact_matches += 1
    engine = DeterministicBacktestEngine(
        enable_cost_feasibility_guard=config["enable_cost_feasibility_guard"],
        require_htf_alignment=config["require_htf_alignment"],
        swing_left=config["swing_left"],
        swing_right=config["swing_right"],
        liquidity_lookback=config["liquidity_lookback"],
        po3_lookback=config["po3_lookback"],
        min_rr=config["min_rr"],
        min_stop_ticks=config["min_stop_ticks"],
        price_step=config["price_step"],
    )
    result = engine.run_backtest(parent, htf)
    baseline = engine.last_exit_policy_reports["BASELINE"]
    filled = {
        trade.signal_id: trade
        for trade in baseline.trades
        if trade.opened_at <= cutoff
    }
    signals = {
        PartialExitBacktester.signal_id(signal): signal
        for signal in result.generated_signals
    }
    if not set(filled).issubset(signals):
        raise RuntimeError("a filled signal is missing from generated signals")
    auditor = IntrabarPathAuditor(
        noise_lookback_bars=policy["noise_lookback_1m_bars"],
        fast_stop_minutes=policy["fast_stop_minutes"],
        minimum_mfe_r=policy["minimum_mfe_r"],
        useful_mfe_r=policy["useful_mfe_r"],
    )
    cost = manifest["cost_context"]
    cost_guard = ExecutionCostFeasibilityGuard(
        commission_rate=cost["commission_rate"],
        slippage_rate=cost["slippage_rate"],
        max_stop_cost_r=cost["max_stop_cost_r"],
        min_net_reward_r=cost["min_net_reward_r"],
    )
    records = []
    for signal_id, trade in sorted(filled.items(), key=lambda item: item[1].opened_at):
        signal = signals[signal_id]
        audit = auditor.audit(
            signal, development_intrabar, signal_id=signal_id
        )
        if audit.entry_time is None:
            raise RuntimeError("coarse filled signal has no one-minute fill")
        coarse_start = trade.opened_at - timedelta(minutes=15)
        if not coarse_start < audit.entry_time <= trade.opened_at:
            raise RuntimeError("one-minute fill is outside the coarse fill bar")
        records.append(
            encode_record(audit, cost_guard.evaluate(signal), trade.opened_at)
        )
    counts = Counter(record["path_class"] for record in records)
    mfes = [record["mfe_r"] for record in records]
    maes = [record["mae_r"] for record in records]
    entry_delays = [record["minutes_to_entry"] for record in records]
    noise = [
        record["stop_to_noise_ratio"] for record in records
        if record["stop_to_noise_ratio"] is not None
    ]
    diagnostics = {
        "same_1m_ambiguities": counts["UNRESOLVED_INTRAMINUTE"],
        "fast_stops_no_mfe": counts["FAST_STOP_NO_MFE"],
        "stops_after_useful_mfe": counts["STOP_AFTER_USEFUL_MFE"],
        "structural_targets": counts["TARGET_REACHED"],
        "target_seen_before_entry": sum(
            record["target_seen_before_entry"] for record in records
        ),
        "median_minutes_to_entry": median(entry_delays) if entry_delays else 0.0,
        "max_minutes_to_entry": max(entry_delays) if entry_delays else 0,
        "median_mfe_r": median(mfes) if mfes else 0.0,
        "median_mae_r": median(maes) if maes else 0.0,
        "median_stop_to_noise_ratio": median(noise) if noise else 0.0,
        "cost_infeasible_filled_signals": sum(
            not record["cost_feasibility"]["approved"] for record in records
        ),
    }
    reference_oos_start = datetime.fromisoformat(
        data["reference_exp0002_oos_start_available_at"].replace("Z", "+00:00")
    )
    guarded_engine = DeterministicBacktestEngine(
        execution_engine=ExecutionEngine(
            commission_rate=float(cost["commission_rate"]),
            slippage_pct=float(cost["slippage_rate"]),
        ),
        enable_cost_feasibility_guard=True,
        max_stop_cost_r=cost["max_stop_cost_r"],
        min_net_reward_r=cost["min_net_reward_r"],
        require_htf_alignment=config["require_htf_alignment"],
        swing_left=config["swing_left"],
        swing_right=config["swing_right"],
        liquidity_lookback=config["liquidity_lookback"],
        po3_lookback=config["po3_lookback"],
        min_rr=config["min_rr"],
        min_stop_ticks=config["min_stop_ticks"],
        price_step=config["price_step"],
    )
    guarded_result = guarded_engine.run_backtest(parent, htf)
    guarded_signals = {
        PartialExitBacktester.signal_id(signal): signal
        for signal in guarded_result.generated_signals
    }
    guarded_baseline = guarded_engine.last_exit_policy_reports["BASELINE"]
    survivor_records = []
    for trade in guarded_baseline.trades:
        if trade.opened_at < reference_oos_start:
            continue
        signal = guarded_signals[trade.signal_id]
        audit = auditor.audit(signal, development_intrabar, signal_id=trade.signal_id)
        if audit.entry_time is None:
            raise RuntimeError("EXP-0002 survivor has no one-minute fill")
        coarse_start = trade.opened_at - timedelta(minutes=15)
        if not coarse_start < audit.entry_time <= trade.opened_at:
            raise RuntimeError("EXP-0002 survivor 1m touch is outside its coarse fill bar")
        survivor_records.append(encode_record(audit, cost_guard.evaluate(signal), trade.opened_at))
    survivor_counts = Counter(
        record["path_class"] for record in survivor_records
    )
    survivor_entry_delays = [
        record["minutes_to_entry"] for record in survivor_records
    ]
    survivor_mfes = [record["mfe_r"] for record in survivor_records]
    survivor_maes = [record["mae_r"] for record in survivor_records]
    survivor_reaudit = {
        "reference_oos_start": reference_oos_start.isoformat(),
        "audited_signals": len(survivor_records),
        "classification_counts": dict(sorted(survivor_counts.items())),
        "same_1m_ambiguities": survivor_counts["UNRESOLVED_INTRAMINUTE"],
        "fast_stops_no_mfe": survivor_counts["FAST_STOP_NO_MFE"],
        "stops_after_low_mfe": survivor_counts["STOP_AFTER_LOW_MFE"],
        "stops_after_useful_mfe": survivor_counts["STOP_AFTER_USEFUL_MFE"],
        "structural_targets": survivor_counts["TARGET_REACHED"],
        "target_seen_before_entry": sum(
            record["target_seen_before_entry"] for record in survivor_records
        ),
        "median_minutes_to_entry": (
            median(survivor_entry_delays) if survivor_entry_delays else 0.0
        ),
        "max_minutes_to_entry": max(survivor_entry_delays) if survivor_entry_delays else 0,
        "median_mfe_r": median(survivor_mfes) if survivor_mfes else 0.0,
        "median_mae_r": median(survivor_maes) if survivor_maes else 0.0,
        "records": survivor_records,
    }
    interpretation = (
        "The audit measures one-minute entry delay, unresolved intraminute ordering, "
        "and post-entry MFE/MAE. A target at or beyond the decision-time market "
        "before a retracement entry is attributed but is not treated as invalidation "
        "without a preregistered order-expiry rule. No threshold is promoted."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DIAGNOSTIC_ONLY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "audited_signals": len(records),
        "classification_counts": dict(sorted(counts.items())),
        "diagnostics": diagnostics,
        "exp0002_oos_survivor_reaudit": survivor_reaudit,
        "records": records,
        "data_integrity": {
            "parent_15m_rows": len(parent),
            "parent_15m_exact_matches": exact_matches,
            "intrabar_1m_rows": len(all_intrabar),
            "development_1m_rows": len(development_intrabar),
        },
        "sealed_forward_oos": {
            "start": forward_start.isoformat(),
            "reserved_1m_rows": len(reserved_intrabar),
            "first_reserved_available_at": (
                reserved_intrabar[0].available_at.isoformat()
                if reserved_intrabar else None
            ),
            "last_reserved_available_at": (
                reserved_intrabar[-1].available_at.isoformat()
                if reserved_intrabar else None
            ),
        },
        "interpretation": interpretation,
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "implementation_sha256": implementation_hash(root),
            "parent_15m_sha256": sha256(paths["parent"]),
            "htf_1h_sha256": sha256(paths["htf"]),
            "intrabar_1m_sha256": sha256(paths["intrabar"]),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0003-entry-path-audit/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    output_dir = manifest_path.parent
    (output_dir / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_dir / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps({k: v for k, v in payload.items() if k != "records"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
