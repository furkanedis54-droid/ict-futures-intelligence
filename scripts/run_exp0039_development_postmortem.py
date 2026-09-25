"""Diagnose EXP-0038 aggregate development evidence without reopening replay data."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT_DIR = ROOT / "experiments" / "EXP-0039-exp0038-development-postmortem"
CONTRACT_PATH = EXPERIMENT_DIR / "postmortem_contract_v1.json"
REPORT_PATH = EXPERIMENT_DIR / "report.json"
MARKDOWN_PATH = EXPERIMENT_DIR / "report.md"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def analyze(source: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    if source["decision"] != contract["required_source_decision"]:
        raise ValueError("EXP-0038 source decision does not match the frozen contract")
    if bool(source["held_out_accessed"]) is not contract["required_held_out_accessed"]:
        raise ValueError("Held-out access state violates the frozen contract")
    if source["development_oos"]["locked_candidate"] is not None:
        raise ValueError("Post-mortem requires an unlocked EXP-0038 candidate")

    cells = source["development_oos"]["cells"]
    if len(cells) != 10:
        raise ValueError("Expected the frozen ten-cell EXP-0038 family")

    rows: list[dict[str, Any]] = []
    for cell_id in sorted(cells):
        cell = cells[cell_id]
        route, target = cell_id.split("|", maxsplit=1)
        trade_count = int(cell["trade_count"])
        stop_count = int(cell["exit_reasons"].get("STOP", 0))
        rows.append({
            "cell_id": cell_id,
            "route": route,
            "target": target,
            "trade_count": trade_count,
            "effective_sample_size": float(cell["effective_sample_size"]),
            "mean_net_r_1x": float(cell["mean_net_r_1x"]),
            "mean_net_r_2x": float(cell["mean_net_r_2x"]),
            "mean_net_r_3x": float(cell["mean_net_r_3x"]),
            "mean_net_r_2x_lower_95": float(cell["mean_net_r_2x_lower_95"]),
            "profit_factor_2x": float(cell["profit_factor_2x"]),
            "holm_adjusted_p_value": float(cell["holm_adjusted_p_value"]),
            "stop_share": round(stop_count / trade_count, 8) if trade_count else None,
        })

    standalone = [row for row in rows if row["route"] != "CONTROLLED_UNION"]
    union = [row for row in rows if row["route"] == "CONTROLLED_UNION"]
    best_1x = max(rows, key=lambda row: row["mean_net_r_1x"])
    best_2x = max(rows, key=lambda row: row["mean_net_r_2x"])
    best_standalone_2x = max(standalone, key=lambda row: row["mean_net_r_2x"])
    best_union_2x = max(union, key=lambda row: row["mean_net_r_2x"])

    checks = {
        "sample_insufficient_all_cells": all(row["trade_count"] < 30 for row in rows),
        "effective_n_insufficient_all_cells": all(
            row["effective_sample_size"] < 20 for row in rows
        ),
        "negative_at_base_cost_all_cells": all(row["mean_net_r_1x"] < 0 for row in rows),
        "negative_at_2x_all_cells": all(
            row["mean_net_r_2x"] < 0 and row["mean_net_r_2x_lower_95"] < 0
            for row in rows
        ),
        "profit_factor_below_one_all_cells": all(
            row["profit_factor_2x"] < 1 for row in rows
        ),
        "holm_not_significant_all_cells": all(
            row["holm_adjusted_p_value"] >= 0.05 for row in rows
        ),
        "stop_dominated_all_cells": all(row["stop_share"] > 0.5 for row in rows),
        "no_target_arm_rescue": all(row["mean_net_r_2x"] <= 0 for row in rows),
        "union_does_not_improve_best_standalone": (
            best_union_2x["mean_net_r_2x"] <= best_standalone_2x["mean_net_r_2x"]
        ),
    }

    return {
        "schema_version": 1,
        "experiment_id": "EXP-0039",
        "status": "COMPLETE_DIAGNOSTIC_ONLY",
        "source_experiment": "EXP-0038",
        "source_decision": source["decision"],
        "source_decision_reason": source["decision_reason"],
        "source_sha256": contract["source_sha256"],
        "held_out_accessed": False,
        "cells_analyzed": len(rows),
        "trade_count_range": [
            min(row["trade_count"] for row in rows),
            max(row["trade_count"] for row in rows),
        ],
        "effective_sample_size_range": [
            min(row["effective_sample_size"] for row in rows),
            max(row["effective_sample_size"] for row in rows),
        ],
        "best_observed_cell_1x": {
            "cell_id": best_1x["cell_id"],
            "mean_net_r": best_1x["mean_net_r_1x"],
        },
        "best_observed_cell_2x": {
            "cell_id": best_2x["cell_id"],
            "mean_net_r": best_2x["mean_net_r_2x"],
        },
        "best_standalone_cell_2x": {
            "cell_id": best_standalone_2x["cell_id"],
            "mean_net_r": best_standalone_2x["mean_net_r_2x"],
        },
        "best_union_cell_2x": {
            "cell_id": best_union_2x["cell_id"],
            "mean_net_r": best_union_2x["mean_net_r_2x"],
        },
        "checks": checks,
        "diagnosis": [
            "SAMPLE_TOO_SMALL_FOR_CONFIRMATORY_CLAIM",
            "WEAKNESS_PRESENT_AT_BASE_COST_NOT_ONLY_STRESS_COST",
            "STOP_DOMINANCE_ACROSS_ALL_TESTED_CELLS",
            "FIXED_TARGET_CHANGE_DID_NOT_RESCUE_ANY_ROUTE",
            "CONTROLLED_UNION_ADDED_FREQUENCY_WITHOUT_EDGE",
        ],
        "terminal_decision": contract["terminal_decision"],
        "next_research_boundary": contract["next_research_boundary"],
        "new_threshold_tested": False,
        "new_route_tested": False,
        "subgroup_mining_performed": False,
        "promotion_authorized": False,
        "runtime_change_authorized": False,
    }


def markdown(report: dict[str, Any]) -> str:
    checks = "\n".join(
        f"- `{name}`: {'YES' if passed else 'NO'}"
        for name, passed in report["checks"].items()
    )
    diagnosis = "\n".join(f"- `{item}`" for item in report["diagnosis"])
    return f"""# EXP-0039 - EXP-0038 Development Post-mortem

Status: **{report['status']}**

- Source decision: **{report['source_decision']}**
- Held-out accessed: **{report['held_out_accessed']}**
- Cells analyzed: **{report['cells_analyzed']}**
- Trade-count range: **{report['trade_count_range'][0]}-{report['trade_count_range'][1]}**
- Best 1x cell: `{report['best_observed_cell_1x']['cell_id']}` at {report['best_observed_cell_1x']['mean_net_r']:.4f} R
- Best 2x cell: `{report['best_observed_cell_2x']['cell_id']}` at {report['best_observed_cell_2x']['mean_net_r']:.4f} R

## Frozen diagnostic checks

{checks}

## Diagnosis

{diagnosis}

Terminal decision: **{report['terminal_decision']}**.

This is a post-outcome aggregate diagnostic, not a new strategy test. It did
not read held-out outcomes, raw minute paths, funding paths, or trade-level
subgroups; it tested no new filter, threshold, route, target, or clock. A new
mechanism requires a separate preregistration and untouched future evidence.
"""


def main() -> int:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    source_path = ROOT / contract["source_report"]
    if sha256(source_path) != contract["source_sha256"]:
        raise ValueError("EXP-0038 report hash drift")
    source = json.loads(source_path.read_text(encoding="utf-8"))
    report = analyze(source, contract)
    REPORT_PATH.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    MARKDOWN_PATH.write_text(markdown(report), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
