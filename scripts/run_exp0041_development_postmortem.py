"""Bounded aggregate-only diagnosis of the immutable EXP-0040 result."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0041-exp0040-development-postmortem"
CONTRACT_PATH = DIRECTORY / "postmortem_contract_v1.json"
REPORT_PATH = DIRECTORY / "report.json"
MARKDOWN_PATH = DIRECTORY / "report.md"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(source: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    if source["decision"] != contract["required_source_decision"]:
        raise ValueError("source decision differs from contract")
    if source["held_out_accessed"] is not contract["required_held_out_accessed"]:
        raise ValueError("held-out access violates post-mortem contract")
    development = source["development_oos"]
    if development["passes_all_gates"] is not False:
        raise ValueError("post-mortem requires failed development gates")
    if development["exclusions"]:
        raise ValueError("aggregate attribution requires zero replay exclusions")
    summary = development["summary"]
    trades = int(summary["trade_count"])
    stops = int(summary["exit_reasons"].get("STOP", 0))
    targets = int(summary["exit_reasons"].get("TARGET", 0))
    if stops + targets != trades:
        raise ValueError("exit counts do not reconcile with trade count")
    mean_1x = float(summary["mean_net_r_1x"])
    mean_2x = float(summary["mean_net_r_2x"])
    mean_3x = float(summary["mean_net_r_3x"])
    checks = {
        "minimum_trade_count_passed": trades >= 30,
        "minimum_effective_n_passed": float(summary["effective_sample_size"]) >= 20,
        "minimum_symbol_breadth_passed": int(summary["symbol_count"]) >= 4,
        "concentration_gate_passed": float(summary["maximum_single_symbol_share"]) <= 0.40,
        "weakness_present_at_base_1x_cost": mean_1x < 0,
        "cost_stress_monotonically_worsens_mean": mean_1x > mean_2x > mean_3x,
        "two_x_lower_bound_not_positive": float(summary["mean_net_r_2x_lower_95"]) <= 0,
        "profit_factor_below_one": float(summary["profit_factor_2x"]) < 1,
        "drawdown_gate_failed": float(summary["max_drawdown_2x_r"]) > 10,
        "three_x_mean_not_positive": mean_3x <= 0,
        "stop_dominated": stops / trades > 0.5,
    }
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0041",
        "status": "COMPLETE_DIAGNOSTIC_ONLY",
        "source_experiment": "EXP-0040",
        "source_sha256": contract["source_sha256"],
        "source_decision": source["decision"],
        "held_out_accessed": False,
        "observations": {
            "trade_count": trades,
            "effective_sample_size": summary["effective_sample_size"],
            "symbol_count": summary["symbol_count"],
            "maximum_single_symbol_share": summary["maximum_single_symbol_share"],
            "mean_net_r_1x": mean_1x,
            "mean_net_r_2x": mean_2x,
            "mean_net_r_3x": mean_3x,
            "incremental_mean_drag_1x_to_2x": round(mean_2x - mean_1x, 8),
            "incremental_mean_drag_2x_to_3x": round(mean_3x - mean_2x, 8),
            "mean_net_r_2x_lower_95": summary["mean_net_r_2x_lower_95"],
            "one_sided_p_value": summary["one_sided_p_value"],
            "profit_factor_2x": summary["profit_factor_2x"],
            "max_drawdown_2x_r": summary["max_drawdown_2x_r"],
            "stop_count": stops,
            "target_count": targets,
            "stop_share": round(stops / trades, 8),
        },
        "checks": checks,
        "diagnosis": [
            "SAMPLE_AND_BREADTH_GATES_PASSED_SO_INSUFFICIENT_N_IS_NOT_THE_PRIMARY_FAILURE",
            "NEGATIVE_AT_BASE_COST_SO_STRESS_COST_IS_AN_AGGRAVATOR_NOT_THE_SOLE_CAUSE",
            "STOP_DOMINANCE_AND_DRAWDOWN_ARE_MATERIAL_BUT_AGGREGATES_CANNOT_IDENTIFY_THE_CAUSAL_REPAIR",
            "EDGE_PROFIT_FACTOR_DRAWDOWN_AND_3X_STRESS_GATES_FAILED_TOGETHER",
            "HELD_OUT_REMAINS_UNOPENED_AND_CANNOT_BE_USED_FOR_RESCUE",
        ],
        "unresolved_causal_questions": [
            "ENTRY_TIMING_VERSUS_STOP_GEOMETRY",
            "LOCATION_QUALITY_VERSUS_BREAKOUT_EXHAUSTION",
            "DESTINATION_REALISM_VERSUS_TIME_EXIT",
            "REGIME_OR_DIRECTION_HETEROGENEITY",
            "SAME_BAR_AMBIGUITY_CONTRIBUTION",
        ],
        "oversight_risks": [
            "Any trade-level, symbol, side, or regime drill-down now would be outcome-informed subgroup mining.",
            "Changing the stop or entry after observing 53 stops would create design bias, not validation.",
            "The current 100-symbol cohort retains survivorship and single-venue limitations.",
            "Aggregate means cannot isolate commission, slippage, and funding contributions exactly.",
            "A new playbook would add interaction and portfolio-correlation risk before it proves standalone edge."
        ],
        "terminal_decision": contract["terminal_decision"],
        "next_research_boundary": contract["next_research_boundary"],
        "subgroup_mining_performed": False,
        "new_rule_tested": False,
        "challenger_nominated": False,
        "runtime_change_authorized": False,
        "live_order_authorized": False,
    }


def markdown(report: dict[str, Any]) -> str:
    observed = report["observations"]
    checks = "\n".join(f"- `{name}`: {'YES' if value else 'NO'}" for name, value in report["checks"].items())
    diagnosis = "\n".join(f"- `{value}`" for value in report["diagnosis"])
    risks = "\n".join(f"- {value}" for value in report["oversight_risks"])
    return f"""# EXP-0041 — EXP-0040 Development Post-mortem

Status: **{report['status']}**

- Trades: **{observed['trade_count']}**
- Effective N: **{observed['effective_sample_size']:.2f}**
- Mean net R (1x/2x/3x): **{observed['mean_net_r_1x']:.4f} / {observed['mean_net_r_2x']:.4f} / {observed['mean_net_r_3x']:.4f}**
- 2x profit factor: **{observed['profit_factor_2x']:.4f}**
- 2x max drawdown: **{observed['max_drawdown_2x_r']:.2f}R**
- Stop share: **{observed['stop_share']:.2%}**
- Held-out accessed: **{report['held_out_accessed']}**

## Fixed diagnostic checks

{checks}

## Diagnosis

{diagnosis}

## Architectural oversight

{risks}

Terminal decision: **{report['terminal_decision']}**.

This diagnostic reads only the immutable aggregate development report. It does
not rerun prices, open held-out evidence, inspect subgroups, or test a rescue.
The stop count is evidence of a symptom, not proof of which rule caused it.
"""


def main() -> int:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    source_path = ROOT / contract["source_report"]
    if sha256(source_path) != contract["source_sha256"]:
        raise ValueError("EXP-0040 immutable result hash drift")
    report = analyze(json.loads(source_path.read_text(encoding="utf-8")), contract)
    REPORT_PATH.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    MARKDOWN_PATH.write_text(markdown(report), encoding="utf-8")
    print(json.dumps({"status": report["status"], "terminal_decision": report["terminal_decision"], "held_out_accessed": report["held_out_accessed"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
