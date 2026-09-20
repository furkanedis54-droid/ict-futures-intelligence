"""Run preregistered EXP-0005 structural freshness ablations."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median

from cli.main import load_candles
from core.domain import ExitPolicy
from data.aggregation import TimeframeAggregator
from engine.backtest import (
    DeterministicBacktestEngine,
    ExecutionEngine,
    IntrabarPathAuditor,
    PartialExitBacktester,
)
from scripts.run_pending_order_lifecycle_ablation import (
    _baseline_plans,
    git_value,
    sha256,
)


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/core/domain/order_lifecycle.py",
        "src/engine/backtest/engine.py",
        "src/engine/backtest/partial_exits.py",
        "scripts/run_pending_order_lifecycle_ablation.py",
        "scripts/run_structural_freshness_ablation.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def build_engine(config: dict, execution: dict, variant: dict):
    return DeterministicBacktestEngine(
        execution_engine=ExecutionEngine(
            commission_rate=float(execution["commission_rate"]),
            slippage_pct=float(execution["slippage_rate"]),
        ),
        enable_cost_feasibility_guard=True,
        max_stop_cost_r=execution["max_stop_cost_r"],
        min_net_reward_r=execution["min_net_reward_r"],
        require_htf_alignment=config["require_htf_alignment"],
        swing_left=config["swing_left"],
        swing_right=config["swing_right"],
        liquidity_lookback=config["liquidity_lookback"],
        po3_lookback=config["po3_lookback"],
        min_rr=config["min_rr"],
        min_stop_ticks=config["min_stop_ticks"],
        price_step=config["price_step"],
        invalidate_pending_on_opposing_mss=variant["invalidate_on_opposing_mss"],
        supersede_pending_on_newer_same_side_signal=variant[
            "supersede_on_newer_same_side_signal"
        ],
        structural_freshness_policy_version=variant["policy_version"],
    )


def evaluate_variant(variant, config, execution, parent, htf, intrabar, oos_start):
    engine = build_engine(config, execution, variant)
    result = engine.run_backtest(parent, htf)
    coarse = engine.last_exit_policy_reports.get("BASELINE")
    filled_ids = {trade.signal_id for trade in coarse.trades} if coarse else set()
    signals = [
        signal for signal in result.generated_signals
        if PartialExitBacktester.signal_id(signal) in filled_ids
    ]
    by_id = {PartialExitBacktester.signal_id(signal): signal for signal in signals}
    if signals:
        report = PartialExitBacktester(
            commission_rate=float(execution["commission_rate"])
        ).evaluate(signals, _baseline_plans(signals), intrabar)
        trades = report.trades
    else:
        trades = ()
    oos_trades = tuple(trade for trade in trades if trade.opened_at >= oos_start)
    summary = (
        PartialExitBacktester.summarize(ExitPolicy.BASELINE, oos_trades)
        if oos_trades else None
    )
    auditor = IntrabarPathAuditor()
    delays = []
    paths = Counter()
    for trade in oos_trades:
        audit = auditor.audit(by_id[trade.signal_id], intrabar, signal_id=trade.signal_id)
        if audit.entry_time is None:
            raise RuntimeError("coarse fill has no causal 1m fill")
        delays.append(audit.minutes_to_entry)
        paths[audit.path_class.value] += 1

    oos_invalidations = [
        item for item in engine.last_order_invalidations
        if item.invalidated_at >= oos_start
    ]
    reasons = Counter(item.reason_code for item in oos_invalidations)
    invalidation_records = [
        {
            "order_id": item.order_id,
            "signal_id": item.signal_id,
            "decision_time": item.decision_time.isoformat(),
            "invalidated_at": item.invalidated_at.isoformat(),
            "reason_code": item.reason_code,
            "stage": item.stage,
            "policy_version": item.policy_version,
            "evidence_ref": item.evidence_ref,
        }
        for item in oos_invalidations
    ]
    return {
        "name": variant["name"],
        "policy_version": variant["policy_version"],
        "rules": {
            "invalidate_on_opposing_mss": variant["invalidate_on_opposing_mss"],
            "supersede_on_newer_same_side_signal": variant[
                "supersede_on_newer_same_side_signal"
            ],
        },
        "full_history": {
            "generated_signals": len(result.generated_signals),
            "filled_signals": len(trades),
            "structural_invalidations": len(engine.last_order_invalidations),
            "cost_rejections": len(engine.last_cost_rejections),
        },
        "oos": {
            "trade_count": len(oos_trades),
            "net_expectancy_r": summary.expectancy_r if summary else 0.0,
            "profit_factor": summary.profit_factor if summary else 0.0,
            "max_drawdown_r": summary.max_drawdown_r if summary else 0.0,
            "net_r": summary.net_r if summary else 0.0,
            "median_minutes_to_entry": median(delays) if delays else 0.0,
            "max_minutes_to_entry": max(delays) if delays else 0,
            "path_counts": dict(sorted(paths.items())),
            "structural_invalidations": len(oos_invalidations),
            "invalidations_by_reason": dict(sorted(reasons.items())),
        },
        "invalidation_records": invalidation_records,
    }


def markdown(payload: dict) -> str:
    rows = []
    for item in payload["variants"]:
        oos = item["oos"]
        rows.append(
            f"| {item['name']} | {oos['trade_count']} | "
            f"{oos['structural_invalidations']} | {oos['net_expectancy_r']:.4f} | "
            f"{oos['profit_factor']:.4f} | {oos['max_drawdown_r']:.4f} | "
            f"{oos['median_minutes_to_entry']:.1f} |"
        )
    return f"""# EXP-0005 - Structural Freshness & Invalidation Ablation

Status: **{payload['status']}**

| Variant | Trades | Invalidations | Expectancy R | Profit factor | Max DD R | Median entry delay min |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

## Decision

{payload['interpretation']}

## Scope limitation

{payload['known_limitation']}

## Data integrity

- Parent 15m exact reconstruction: {payload['data_integrity']['parent_15m_exact_matches']}/{payload['data_integrity']['parent_15m_rows']}
- Development 1m rows: {payload['data_integrity']['development_1m_rows']}
- Sealed forward-OOS rows not consumed: {payload['sealed_forward_oos']['reserved_1m_rows']}
- Sealed forward-OOS start: `{payload['sealed_forward_oos']['start']}`

## Reproducibility

- Git revision: `{payload['reproducibility']['git_revision']}`
- Dirty working tree: `{payload['reproducibility']['git_dirty']}`
- Implementation hash: `{payload['reproducibility']['implementation_sha256']}`
"""


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = manifest["dataset"]
    paths = {
        "parent": root / data["parent_15m_path"],
        "htf": root / data["htf_1h_path"],
        "intrabar": root / data["intrabar_1m_path"],
    }
    hashes = {
        "parent": data["parent_15m_sha256"],
        "htf": data["htf_1h_sha256"],
        "intrabar": data["intrabar_1m_sha256"],
    }
    for name, path in paths.items():
        if sha256(path) != hashes[name]:
            raise ValueError(f"{name} dataset hash differs from registration")
    parent = load_candles(paths["parent"], symbol=data["symbol"], timeframe="15m")
    htf = load_candles(paths["htf"], symbol=data["symbol"], timeframe="1h")
    all_intrabar = load_candles(paths["intrabar"], symbol=data["symbol"], timeframe="1m")
    cutoff = datetime.fromisoformat(data["development_cutoff_available_at"].replace("Z", "+00:00"))
    sealed_start = datetime.fromisoformat(data["sealed_forward_oos_15m_start"].replace("Z", "+00:00"))
    oos_start = datetime.fromisoformat(data["reference_oos_start_available_at"].replace("Z", "+00:00"))
    intrabar = [item for item in all_intrabar if item.available_at <= cutoff]
    reserved = [item for item in all_intrabar if item.available_at > cutoff]
    if any(item.available_at >= sealed_start for item in intrabar):
        raise RuntimeError("sealed forward-OOS data entered EXP-0005")

    reconstructed = TimeframeAggregator().aggregate_candles(intrabar, "15m")
    by_time = {item.event_time: item for item in reconstructed}
    exact = 0
    for candle in parent:
        derived = by_time.get(candle.event_time)
        if derived is None or any(
            abs(left - right) > 1e-8
            for left, right in zip(
                (candle.open, candle.high, candle.low, candle.close, candle.volume),
                (derived.open, derived.high, derived.low, derived.close, derived.volume),
            )
        ):
            raise RuntimeError("1m data does not reconstruct the 15m parent stream")
        exact += 1

    variants = [
        evaluate_variant(
            item,
            manifest["strategy_config"],
            manifest["execution_config"],
            parent,
            htf,
            intrabar,
            oos_start,
        )
        for item in manifest["variants"]
    ]
    baseline = variants[0]["oos"]
    for item in variants:
        item["versus_baseline"] = {
            "expectancy_r_delta": item["oos"]["net_expectancy_r"] - baseline["net_expectancy_r"],
            "max_drawdown_r_delta": item["oos"]["max_drawdown_r"] - baseline["max_drawdown_r"],
            "trade_count_delta": item["oos"]["trade_count"] - baseline["trade_count"],
        }
    nominees = [
        item["name"] for item in variants[1:]
        if item["oos"]["net_expectancy_r"] > baseline["net_expectancy_r"]
        and item["oos"]["max_drawdown_r"] < baseline["max_drawdown_r"]
        and item["oos"]["trade_count"] >= max(3, baseline["trade_count"] // 2)
    ]
    interpretation = (
        "Sealed-forward nominees: "
        f"{', '.join(nominees) if nominees else 'none'}. This known window is "
        "diagnostic only; nomination is not production approval."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DIAGNOSTIC_ONLY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "oos_window": {"start": oos_start.isoformat(), "end": cutoff.isoformat()},
        "variants": variants,
        "sealed_forward_nominees": nominees,
        "interpretation": interpretation,
        "known_limitation": manifest["known_limitation"],
        "data_integrity": {
            "parent_15m_rows": len(parent),
            "parent_15m_exact_matches": exact,
            "development_1m_rows": len(intrabar),
        },
        "sealed_forward_oos": {
            "start": sealed_start.isoformat(),
            "reserved_1m_rows": len(reserved),
        },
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
    parser.add_argument("--manifest", default="experiments/EXP-0005-structural-freshness/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps({k: v for k, v in payload.items() if k != "variants"}, indent=2))
    print(json.dumps({item["name"]: item["oos"] for item in payload["variants"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
