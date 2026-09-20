"""Run preregistered EXP-0010 entry-economics threshold ablations."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import mean, median

from cli.main import load_candles
from core.domain import TradeManagementPolicy
from data.aggregation import TimeframeAggregator
from engine.backtest import ActiveTradeManager, PartialExitBacktester
from risk import CostAwareEntryThresholdPolicy
from scripts.run_liquidity_sweep_alpha_ablation import build_engine
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/risk/guards.py",
        "src/engine/backtest/active_management.py",
        "src/engine/backtest/partial_exits.py",
        "scripts/run_cost_feasibility_min_rr_ablation.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def bootstrap_expectancy(values, *, seed):
    if not values:
        return [0.0, 0.0]
    rng = random.Random(seed)
    estimates = sorted(mean(rng.choices(values, k=len(values))) for _ in range(10_000))
    return [estimates[249], estimates[9749]]


def report_metrics(report, *, seed):
    values = [trade.realized_r for trade in report.trades]
    return {
        "trade_count": len(report.trades),
        "gross_expectancy_r": report.gross_expectancy_r,
        "net_expectancy_r": report.expectancy_r,
        "expectancy_r_bootstrap_95pct": bootstrap_expectancy(values, seed=seed),
        "profit_factor": report.profit_factor,
        "max_drawdown_r": report.max_drawdown_r,
        "net_r": report.net_r,
        "fee_drag_r": report.fee_drag_r,
        "fee_drag_r_per_trade": report.fee_drag_r / len(report.trades) if report.trades else 0.0,
        "win_rate": report.win_rate,
    }


def markdown(payload):
    rows = []
    for item in payload["policies"]:
        m = item["oos"]
        rows.append(
            f"| {item['name']} | {m['trade_count']} | {item['rejected_count']} | "
            f"{m['gross_expectancy_r']:.4f} | {m['fee_drag_r_per_trade']:.4f} | "
            f"{m['net_expectancy_r']:.4f} | {m['profit_factor']:.4f} | "
            f"{m['max_drawdown_r']:.4f} | {item['gate_outcome']} |"
        )
    return f"""# EXP-0010 - Cost-Feasibility & Min-RR Entry Thresholds

Status: **{payload['status']}**

| Policy | Trades | Vetoes | Gross Exp R | Fee R/trade | Net Exp R | PF | Max DD R | Gate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
{chr(10).join(rows)}

## Decision

{payload['interpretation']}

## Causality and scope

- The frozen 11-trade development-OOS population uses `STRONG_RECLAIM`, static targets and causal next-bar breakeven after 1R.
- Each veto uses only signal-time entry, structural stop, structural target and declared fee assumptions.
- Every rejection carries stage `RISK_ENTRY_ECONOMICS`, a reason code, observed cost/RR values and thresholds.
- This fixed-candidate ablation does not credit filtered trades with hypothetical capital-release opportunities.
- The sealed-forward suffix was not read into the experiment window.

## Data integrity

- Parent 15m exact reconstruction: {payload['data_integrity']['parent_15m_exact_matches']}/{payload['data_integrity']['parent_15m_rows']}
- Development 1m rows: {payload['data_integrity']['development_1m_rows']}
- Reserved sealed-forward 1m rows: {payload['sealed_forward_oos']['reserved_1m_rows']} from {payload['sealed_forward_oos']['start']}
- EXP-0009 baseline reproduced: {payload['data_integrity']['reference_reproduced']}

No result authorizes production use.
"""


def run(root: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = manifest["dataset"]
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
    all_intrabar = load_candles(paths["intrabar"], symbol=data["symbol"], timeframe="1m")
    cutoff = datetime.fromisoformat(data["development_cutoff_available_at"].replace("Z", "+00:00"))
    sealed_start = datetime.fromisoformat(data["sealed_forward_oos_15m_start"].replace("Z", "+00:00"))
    oos_start = datetime.fromisoformat(data["reference_oos_start_available_at"].replace("Z", "+00:00"))
    intrabar = [item for item in all_intrabar if item.available_at <= cutoff]
    reserved = [item for item in all_intrabar if item.available_at > cutoff]
    if any(item.available_at >= sealed_start for item in intrabar):
        raise RuntimeError("sealed forward-OOS data entered EXP-0010")

    reconstructed = TimeframeAggregator().aggregate_candles(intrabar, "15m")
    by_time = {item.event_time: item for item in reconstructed}
    exact = 0
    for item in parent:
        derived = by_time.get(item.event_time)
        if derived is None or any(
            abs(left - right) > 1e-8
            for left, right in zip(
                (item.open, item.high, item.low, item.close, item.volume),
                (derived.open, derived.high, derived.low, derived.close, derived.volume),
            )
        ):
            raise RuntimeError("1m data does not reconstruct the 15m parent stream")
        exact += 1

    quality = manifest["alpha_quality"]
    variant = {
        "require_strong_sweep_reclaim": quality["require_strong_sweep_reclaim"],
        "require_mss_displacement": quality["require_mss_displacement"],
        "policy_version": quality["policy_version"],
    }
    thresholds = {
        "min_sweep_reclaim_ratio": quality["min_sweep_reclaim_ratio"],
        "min_mss_body_fraction": quality["min_mss_body_fraction"],
        "min_mss_break_extension_fraction": quality["min_mss_break_extension_fraction"],
    }
    engine = build_engine(
        manifest["shared_strategy_config"], manifest["execution_config"], thresholds, variant,
    )
    result = engine.run_backtest(parent, htf)
    coarse = engine.last_exit_policy_reports["BASELINE"]
    filled_ids = {trade.signal_id for trade in coarse.trades}
    signals = [
        signal for signal in result.generated_signals
        if PartialExitBacktester.signal_id(signal) in filled_ids
    ]
    plans = engine.last_exit_plans["BASELINE"]
    manager = ActiveTradeManager(
        commission_rate=float(manifest["execution_config"]["commission_rate"])
    )
    full_baseline = manager.evaluate(
        signals, plans, intrabar, TradeManagementPolicy.BREAKEVEN_AFTER_1R
    )
    baseline_oos_trades = tuple(
        trade for trade in full_baseline.trades if trade.opened_at >= oos_start
    )
    oos_ids = {trade.signal_id for trade in baseline_oos_trades}
    oos_signals = [
        signal for signal in signals
        if PartialExitBacktester.signal_id(signal) in oos_ids
    ]
    if len(oos_signals) != len(oos_ids):
        raise RuntimeError("OOS trade population does not map one-to-one to signals")

    outputs = []
    for registered in manifest["entry_threshold_policies"]:
        policy = CostAwareEntryThresholdPolicy(
            commission_rate=manifest["execution_config"]["commission_rate"],
            slippage_rate=manifest["execution_config"]["slippage_rate"],
            max_stop_cost_r=registered["max_stop_cost_r"],
            min_net_reward_r=registered["min_net_reward_r"],
            min_gross_reward_r=registered["min_gross_reward_r"],
            policy_version=f"exp-0010-{registered['name'].lower()}",
        )
        approved, records, approved_costs = [], [], []
        reasons = Counter()
        for signal in oos_signals:
            decision = policy.evaluate(signal)
            if decision.approved:
                approved.append(signal)
                approved_costs.append(float(decision.estimated_stop_cost_r))
                continue
            reasons[decision.reason_code] += 1
            records.append({
                "signal_id": PartialExitBacktester.signal_id(signal),
                "decision_time": signal.created_at.isoformat(),
                "stage": decision.stage,
                "reason_code": decision.reason_code,
                "observed_gross_reward_r": float(decision.gross_reward_r),
                "observed_stop_cost_r": float(decision.estimated_stop_cost_r),
                "observed_net_reward_r": float(decision.net_reward_r),
                "min_gross_reward_r": float(decision.min_gross_reward_r),
                "max_stop_cost_r": float(decision.max_stop_cost_r),
                "min_net_reward_r": float(decision.min_net_reward_r),
                "policy_version": decision.policy_version,
            })
        approved_plans = {
            PartialExitBacktester.signal_key(signal): plans[PartialExitBacktester.signal_key(signal)]
            for signal in approved
        }
        report = manager.evaluate(
            approved,
            approved_plans,
            intrabar,
            TradeManagementPolicy.BREAKEVEN_AFTER_1R,
        ) if approved else ActiveTradeManager.summarize(
            TradeManagementPolicy.BREAKEVEN_AFTER_1R, ()
        )
        outputs.append({
            "name": registered["name"],
            "thresholds": registered,
            "oos": report_metrics(report, seed=manifest["seed"]),
            "rejected_count": len(records),
            "rejections_by_reason": dict(sorted(reasons.items())),
            "rejection_records": records,
            "survivor_stop_cost_r": {
                "mean": mean(approved_costs) if approved_costs else 0.0,
                "median": median(approved_costs) if approved_costs else 0.0,
                "max": max(approved_costs, default=0.0),
            },
        })

    baseline = outputs[0]["oos"]
    reference = manifest["reference_metrics"]
    reference_reproduced = (
        baseline["trade_count"] == reference["trade_count"]
        and abs(baseline["gross_expectancy_r"] - reference["gross_expectancy_r"]) < 1e-12
        and abs(baseline["net_expectancy_r"] - reference["net_expectancy_r"]) < 1e-12
        and abs(baseline["profit_factor"] - reference["profit_factor"]) < 1e-12
        and abs(baseline["max_drawdown_r"] - reference["max_drawdown_r"]) < 1e-12
    )
    if not reference_reproduced:
        raise RuntimeError("CURRENT_BASELINE failed to reproduce EXP-0009")

    passing = []
    for item in outputs:
        m = item["oos"]
        gate = (
            m["trade_count"] >= 5
            and m["net_expectancy_r"] > 0.0
            and m["profit_factor"] > 1.0
            and m["max_drawdown_r"] <= baseline["max_drawdown_r"]
            and item["rejected_count"] + m["trade_count"] == baseline["trade_count"]
        )
        item["gate_outcome"] = "PASS" if gate else "FAIL"
        item["versus_baseline"] = {
            "net_expectancy_r_delta": m["net_expectancy_r"] - baseline["net_expectancy_r"],
            "fee_drag_r_per_trade_delta": m["fee_drag_r_per_trade"] - baseline["fee_drag_r_per_trade"],
            "profit_factor_delta": m["profit_factor"] - baseline["profit_factor"],
            "max_drawdown_r_delta": m["max_drawdown_r"] - baseline["max_drawdown_r"],
        }
        if item is not outputs[0] and gate:
            passing.append(item["name"])
    interpretation = (
        "Positive-expectancy sealed-forward nominees: "
        f"{', '.join(passing) if passing else 'none'}. "
        "This fixed 11-trade development sample cannot establish edge."
    )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "DIAGNOSTIC_ONLY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "oos_window": {"start": oos_start.isoformat(), "end": cutoff.isoformat()},
        "policies": outputs,
        "sealed_forward_nominees": passing,
        "interpretation": interpretation,
        "data_integrity": {
            "parent_15m_rows": len(parent),
            "parent_15m_exact_matches": exact,
            "development_1m_rows": len(intrabar),
            "reference_reproduced": reference_reproduced,
            "attributed_population": len(oos_signals),
        },
        "sealed_forward_oos": {"start": sealed_start.isoformat(), "reserved_1m_rows": len(reserved)},
        "limitations": [
            "Only 11 development-OOS filled trades; threshold comparisons are fragile.",
            "Fixed-candidate ablation does not simulate later opportunities unlocked by vetoed orders.",
            "Single symbol and fee schedule; spread, funding, latency and partial fills remain unmodeled.",
        ],
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "implementation_sha256": implementation_hash(root),
            "parent_15m_sha256": sha256(paths["parent"]),
            "htf_1h_sha256": sha256(paths["htf"]),
            "intrabar_1m_sha256": sha256(paths["intrabar"]),
            "seed": manifest["seed"],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0010-cost-feasibility-min-rr/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps({item["name"]: item["oos"] for item in payload["policies"]}, indent=2))
    print(json.dumps({"nominees": payload["sealed_forward_nominees"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
