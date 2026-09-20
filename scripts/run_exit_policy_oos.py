"""Run the preregistered EXP-0001 chronological exit-policy comparison."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import subprocess
from datetime import datetime
from pathlib import Path
from statistics import mean

from cli.main import load_candles
from engine.backtest import DeterministicBacktestEngine, PartialExitBacktester


POLICIES = ("BASELINE", "VARIANT_A", "VARIANT_B")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/core/domain/exit_plan.py",
        "src/engine/strategy/targets.py",
        "src/engine/backtest/partial_exits.py",
        "src/engine/backtest/engine.py",
        "scripts/run_exit_policy_oos.py",
    ):
        path = root / relative
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _git_value(root: Path, *args: str) -> str:
    return subprocess.check_output(
        ("git", *args), cwd=root, text=True, encoding="utf-8"
    ).strip()


def _bootstrap_expectancy(values: list[float], *, seed: int) -> list[float]:
    if not values:
        return [0.0, 0.0]
    rng = random.Random(seed)
    estimates = sorted(
        mean(rng.choices(values, k=len(values))) for _ in range(10_000)
    )
    return [estimates[249], estimates[9749]]


def _result_payload(report, *, seed: int) -> dict:
    values = [trade.realized_r for trade in report.trades]
    exit_reasons: dict[str, int] = {}
    for trade in report.trades:
        exit_reasons[trade.exit_reason] = exit_reasons.get(trade.exit_reason, 0) + 1
    return {
        "trade_count": len(report.trades),
        "net_expectancy_r": report.expectancy_r,
        "expectancy_r_bootstrap_95pct": _bootstrap_expectancy(values, seed=seed),
        "gross_expectancy_r": report.gross_expectancy_r,
        "profit_factor": report.profit_factor,
        "max_drawdown_r": report.max_drawdown_r,
        "fee_drag_r": report.fee_drag_r,
        "net_r": report.net_r,
        "win_rate": report.win_rate,
        "target_hits": dict(report.target_hits),
        "exit_reasons": dict(sorted(exit_reasons.items())),
    }


def _markdown(payload: dict) -> str:
    rows = []
    for name in POLICIES:
        item = payload["oos_results"][name]
        ci = item["expectancy_r_bootstrap_95pct"]
        rows.append(
            f"| {name} | {item['trade_count']} | {item['net_expectancy_r']:.4f}R "
            f"| [{ci[0]:.4f}, {ci[1]:.4f}] | {item['profit_factor']:.3f} "
            f"| {item['max_drawdown_r']:.4f}R | {item['fee_drag_r']:.4f}R "
            f"| {item['win_rate']:.2%} |"
        )
    deltas = []
    for name in ("VARIANT_A", "VARIANT_B"):
        item = payload["comparison_to_baseline"][name]
        deltas.append(
            f"| {name} | {item['expectancy_delta_r']:+.4f}R "
            f"| {item['profit_factor_delta']:+.3f} "
            f"| {item['max_drawdown_delta_r']:+.4f}R "
            f"| {item['gate_outcome']} |"
        )
    limitations = "\n".join(
        f"- {item}" for item in payload["limitations"]
    )
    return f"""# EXP-0001 — Exit Policy OOS Report

Status: **{payload['decision']}**
Generated: `{payload['generated_at']}`
OOS window: `{payload['oos_window']['start']}` to `{payload['oos_window']['end']}`

## OOS results

| Policy | Trades | Net expectancy | Bootstrap 95% CI | Profit factor | Max drawdown | Fee drag | Win rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

## Difference from baseline

Negative max-drawdown delta means a smaller drawdown.

| Policy | Expectancy delta | PF delta | Max-DD delta | Preregistered gate |
| --- | ---: | ---: | ---: | --- |
{chr(10).join(deltas)}

## Funnel and reproducibility

- Full-history generated signals: {payload['funnel']['generated_signals_full_history']}
- Full-history filled signals: {payload['funnel']['filled_signals_full_history']}
- OOS filled signals compared identically across policies: {payload['funnel']['oos_filled_signals']}
- Git revision: `{payload['reproducibility']['git_revision']}` (dirty: `{payload['reproducibility']['git_dirty']}`)
- Implementation hash: `{payload['reproducibility']['implementation_sha256']}`
- LTF dataset hash: `{payload['reproducibility']['ltf_sha256']}`
- HTF dataset hash: `{payload['reproducibility']['htf_sha256']}`

## Interpretation

{payload['interpretation']}

## Limitations

{limitations}
"""


def run(root: Path, manifest_path: Path) -> dict:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dataset = manifest["dataset"]
    config = manifest["strategy_config"]
    execution = manifest["execution_assumptions"]
    ltf_path = root / dataset["ltf_path"]
    htf_path = root / dataset["htf_path"]
    if _sha256(ltf_path) != dataset["ltf_sha256"]:
        raise ValueError("LTF dataset hash differs from preregistration")
    if _sha256(htf_path) != dataset["htf_sha256"]:
        raise ValueError("HTF dataset hash differs from preregistration")

    candles = load_candles(ltf_path, symbol=dataset["symbol"], timeframe=dataset["ltf_timeframe"])
    htf_candles = load_candles(htf_path, symbol=dataset["symbol"], timeframe=dataset["htf_timeframe"])
    oos_start = datetime.fromisoformat(dataset["oos_start_available_at"].replace("Z", "+00:00"))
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
    result = engine.run_backtest(candles, htf_candles)
    full_reports = engine.last_exit_policy_reports
    if set(full_reports) != set(POLICIES):
        raise RuntimeError("all three exit-policy reports are required")

    backtester = PartialExitBacktester(
        commission_rate=execution["commission_rate_per_side"]
    )
    oos_reports = {}
    signal_sets = []
    for name in POLICIES:
        trades = tuple(
            trade for trade in full_reports[name].trades
            if trade.opened_at >= oos_start
        )
        oos_reports[name] = backtester.summarize(full_reports[name].policy, trades)
        signal_ids = [trade.signal_id for trade in trades]
        if len(signal_ids) != len(set(signal_ids)):
            raise RuntimeError(f"{name} contains duplicate OOS signal identities")
        signal_sets.append(set(signal_ids))
    if any(items != signal_sets[0] for items in signal_sets[1:]):
        raise RuntimeError("exit policies do not share the same OOS filled signals")

    seed = manifest["seed"]
    metrics = {
        name: _result_payload(oos_reports[name], seed=seed)
        for name in POLICIES
    }
    baseline = metrics["BASELINE"]
    comparisons = {}
    for name in ("VARIANT_A", "VARIANT_B"):
        item = metrics[name]
        expectancy_improved = item["net_expectancy_r"] > baseline["net_expectancy_r"]
        drawdown_improved = item["max_drawdown_r"] < baseline["max_drawdown_r"]
        comparisons[name] = {
            "expectancy_delta_r": item["net_expectancy_r"] - baseline["net_expectancy_r"],
            "profit_factor_delta": item["profit_factor"] - baseline["profit_factor"],
            "max_drawdown_delta_r": item["max_drawdown_r"] - baseline["max_drawdown_r"],
            "expectancy_improved": expectancy_improved,
            "drawdown_improved": drawdown_improved,
            "gate_outcome": "PASS" if expectancy_improved and drawdown_improved else "FAIL",
        }
    trade_count = len(oos_reports["BASELINE"].trades)
    minimum = manifest["decision_rule"]["minimum_oos_trades_for_directional_conclusion"]
    passing = [name for name, item in comparisons.items() if item["gate_outcome"] == "PASS"]
    if trade_count < minimum:
        decision = "MORE_DATA"
        interpretation = (
            f"Only {trade_count} OOS filled signals are available versus the preregistered "
            f"minimum of {minimum}. Metric differences are descriptive and do not justify "
            "a production change."
        )
    elif passing:
        decision = "RESEARCH_CANDIDATE_ONLY"
        interpretation = (
            f"{', '.join(passing)} passed the expectancy-and-drawdown research gate. "
            "This single-symbol holdout is not sufficient for production admission."
        )
    else:
        decision = "REJECT"
        interpretation = "Neither variant improved both OOS expectancy R and max drawdown R."

    return {
        "experiment_id": manifest["experiment_id"],
        "generated_at": datetime.now().astimezone().isoformat(),
        "decision": decision,
        "interpretation": interpretation,
        "oos_window": {
            "start": oos_start.isoformat(),
            "end": candles[-1].available_at.isoformat(),
        },
        "oos_results": metrics,
        "comparison_to_baseline": comparisons,
        "funnel": {
            "generated_signals_full_history": len(result.generated_signals),
            "filled_signals_full_history": len(result.executed_trades),
            "oos_filled_signals": trade_count,
            "diagnostics_full_history": engine.last_diagnostics,
        },
        "reproducibility": {
            "git_revision": _git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(_git_value(root, "status", "--porcelain")),
            "implementation_sha256": _implementation_hash(root),
            "ltf_sha256": _sha256(ltf_path),
            "htf_sha256": _sha256(htf_path),
            "seed": seed,
            "manifest": str(manifest_path.relative_to(root)).replace("\\", "/"),
        },
        "limitations": [
            "Single symbol and one short chronological holdout; no cross-market or regime replication.",
            "Spread, slippage, funding, partial fills, latency, and quantity/tick rounding beyond the stop guard are not modeled.",
            "OHLC bars do not reveal intrabar path; stop-first handling is deliberately conservative.",
            "Counterfactual exits reuse the production-filled signal population and do not alter subsequent entry selection or portfolio exposure.",
            "Bootstrap intervals resample trades independently and do not model serial dependence.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0001-exit-policy-oos/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    output_dir = manifest_path.parent
    (output_dir / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output_dir / "report.md").write_text(_markdown(payload), encoding="utf-8")
    print(json.dumps(payload["oos_results"], indent=2, sort_keys=True))
    print(f"decision={payload['decision']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
