"""Run the preregistered EXP-0002 execution-cost safety audit."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from collections import Counter
from datetime import datetime
from pathlib import Path
from statistics import median

from cli.main import load_candles
from engine.backtest import DeterministicBacktestEngine, ExecutionEngine, PartialExitBacktester


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_value(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ("git", *args), cwd=root, text=True, encoding="utf-8"
    ).strip()


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/risk/guards.py",
        "src/engine/backtest/engine.py",
        "src/engine/backtest/execution.py",
        "src/engine/backtest/portfolio.py",
        "scripts/run_cost_feasibility_oos.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def markdown(payload: dict) -> str:
    reasons = "\n".join(
        f"- `{name}`: {count}"
        for name, count in payload["oos_cost_rejections"]["by_reason"].items()
    ) or "- None"
    baseline = payload["oos_survivor_baseline"]
    return f"""# EXP-0002 — Execution-Cost Feasibility OOS Audit

Status: **{payload['status']}**

OOS window: `{payload['oos_window']['start']}` to `{payload['oos_window']['end']}`

## Funnel

- Full-history cost vetoes: {payload['full_history']['cost_rejections']}
- OOS cost vetoes: {payload['oos_cost_rejections']['count']}
- OOS filled survivors: {baseline['trade_count']}
- Full-history entry-bar stop ambiguities after veto: {payload['full_history']['entry_bar_stop_ambiguities']}

## OOS rejection attribution

{reasons}

- Median rejected stop-cost R: {payload['oos_cost_rejections']['median_stop_cost_r']:.4f}R
- Minimum rejected stop-cost R: {payload['oos_cost_rejections']['min_stop_cost_r']:.4f}R
- Maximum rejected stop-cost R: {payload['oos_cost_rejections']['max_stop_cost_r']:.4f}R

## Survivor baseline (descriptive only)

- Net expectancy: {baseline['net_expectancy_r']:.4f}R
- Profit factor: {baseline['profit_factor']:.3f}
- Max drawdown: {baseline['max_drawdown_r']:.4f}R
- Entry-bar ambiguity exits: {baseline['entry_bar_stop_ambiguities']}

These metrics use a filtered population and are not directly comparable to
EXP-0001 as evidence of edge.

## Reproducibility

- Git revision: `{payload['reproducibility']['git_revision']}`
- Dirty working tree: `{payload['reproducibility']['git_dirty']}`
- Implementation hash: `{payload['reproducibility']['implementation_sha256']}`
"""


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = manifest["dataset"]
    config = manifest["strategy_config"]
    policy = manifest["cost_policy"]
    ltf_path = root / data["ltf_path"]
    htf_path = root / data["htf_path"]
    if sha256(ltf_path) != data["ltf_sha256"] or sha256(htf_path) != data["htf_sha256"]:
        raise ValueError("dataset hash differs from preregistration")
    candles = load_candles(
        ltf_path, symbol=data["symbol"], timeframe=data["ltf_timeframe"]
    )
    htf_candles = load_candles(
        htf_path, symbol=data["symbol"], timeframe=data["htf_timeframe"]
    )
    oos_start = datetime.fromisoformat(
        data["oos_start_available_at"].replace("Z", "+00:00")
    )
    engine = DeterministicBacktestEngine(
        execution_engine=ExecutionEngine(
            commission_rate=float(policy["commission_rate"]),
            slippage_pct=float(policy["slippage_rate"]),
        ),
        enable_cost_feasibility_guard=True,
        max_stop_cost_r=policy["max_stop_cost_r"],
        min_net_reward_r=policy["min_net_reward_r"],
        require_htf_alignment=config["require_htf_alignment"],
        swing_left=config["swing_left"],
        swing_right=config["swing_right"],
        liquidity_lookback=config["liquidity_lookback"],
        po3_lookback=config["po3_lookback"],
        min_rr=config["min_rr"],
        min_stop_ticks=config["min_stop_ticks"],
        price_step=config["price_step"],
    )
    result = engine.run_backtest(candles, htf_candles)
    oos_rejections = [
        item for item in engine.last_cost_rejections
        if item.decision_time >= oos_start
    ]
    costs = [float(item.estimated_stop_cost_r) for item in oos_rejections]
    full_baseline = engine.last_exit_policy_reports.get("BASELINE")
    if full_baseline is None:
        oos_trades = ()
        survivor = None
    else:
        oos_trades = tuple(
            trade for trade in full_baseline.trades if trade.opened_at >= oos_start
        )
        survivor = PartialExitBacktester.summarize(full_baseline.policy, oos_trades)
    reasons = Counter(item.reason_code for item in oos_rejections)
    ambiguity_count = sum(
        trade.exit_reason == "ENTRY_BAR_STOP_AMBIGUITY" for trade in oos_trades
    )
    survivor_payload = {
        "trade_count": len(oos_trades),
        "net_expectancy_r": survivor.expectancy_r if survivor else 0.0,
        "profit_factor": survivor.profit_factor if survivor else 0.0,
        "max_drawdown_r": survivor.max_drawdown_r if survivor else 0.0,
        "entry_bar_stop_ambiguities": ambiguity_count,
    }
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "SAFETY_FILTER_ACTIVE" if oos_rejections else "NO_EFFECT",
        "generated_at": datetime.now().astimezone().isoformat(),
        "oos_window": {
            "start": oos_start.isoformat(),
            "end": candles[-1].available_at.isoformat(),
        },
        "full_history": {
            "generated_signals": len(result.generated_signals),
            "filled_signals": len(result.executed_trades),
            "cost_rejections": len(engine.last_cost_rejections),
            "entry_bar_stop_ambiguities": engine.last_diagnostics[
                "entry_bar_stop_ambiguities"
            ],
            "diagnostics": engine.last_diagnostics,
        },
        "oos_cost_rejections": {
            "count": len(oos_rejections),
            "by_reason": dict(sorted(reasons.items())),
            "min_stop_cost_r": min(costs) if costs else 0.0,
            "median_stop_cost_r": median(costs) if costs else 0.0,
            "max_stop_cost_r": max(costs) if costs else 0.0,
        },
        "oos_survivor_baseline": survivor_payload,
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "implementation_sha256": implementation_hash(root),
            "ltf_sha256": sha256(ltf_path),
            "htf_sha256": sha256(htf_path),
        },
        "limitation": (
            "Safety-filter survivor metrics use a different trade population and "
            "cannot establish incremental edge versus EXP-0001."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0002-cost-feasibility-oos/manifest.json",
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
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
