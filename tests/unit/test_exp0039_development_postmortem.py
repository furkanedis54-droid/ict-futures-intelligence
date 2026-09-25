from copy import deepcopy

from scripts.run_exp0039_development_postmortem import analyze


CONTRACT = {
    "required_source_decision": "INCONCLUSIVE",
    "required_held_out_accessed": False,
    "source_sha256": "fixed",
    "terminal_decision": "NO_REVISION_NOMINATED_FROM_AGGREGATE_EVIDENCE",
    "next_research_boundary": "new evidence required",
}


def _cell(mean_1x: float, mean_2x: float, route_index: int) -> dict:
    return {
        "trade_count": 10 + route_index,
        "effective_sample_size": 8.0,
        "mean_net_r_1x": mean_1x,
        "mean_net_r_2x": mean_2x,
        "mean_net_r_3x": mean_2x - 0.2,
        "mean_net_r_2x_lower_95": mean_2x - 0.4,
        "profit_factor_2x": 0.6,
        "holm_adjusted_p_value": 1.0,
        "exit_reasons": {"STOP": 7 + route_index, "TARGET": 3},
    }


def _source() -> dict:
    routes = [
        "WICK_REJECTION_5M",
        "WICK_REJECTION_15M",
        "CHOCH_5M",
        "CHOCH_1M_LEGACY",
        "CONTROLLED_UNION",
    ]
    cells = {}
    for index, route in enumerate(routes):
        cells[f"{route}|2R"] = _cell(-0.2 - index * 0.1, -0.4 - index * 0.1, index)
        cells[f"{route}|3R"] = _cell(-0.1 - index * 0.1, -0.3 - index * 0.1, index)
    return {
        "decision": "INCONCLUSIVE",
        "decision_reason": "NO_DEVELOPMENT_CELL_CLEARED_ALL_FROZEN_GATES",
        "held_out_accessed": False,
        "development_oos": {
            "cells": cells,
            "passing_cells": [],
            "locked_candidate": None,
        },
    }


def test_postmortem_attributes_aggregate_failure_without_nominating_revision() -> None:
    report = analyze(_source(), CONTRACT)

    assert report["cells_analyzed"] == 10
    assert all(report["checks"].values())
    assert report["held_out_accessed"] is False
    assert report["new_threshold_tested"] is False
    assert report["promotion_authorized"] is False
    assert report["terminal_decision"] == CONTRACT["terminal_decision"]


def test_postmortem_rejects_held_out_access() -> None:
    source = deepcopy(_source())
    source["held_out_accessed"] = True

    try:
        analyze(source, CONTRACT)
    except ValueError as exc:
        assert "Held-out access" in str(exc)
    else:
        raise AssertionError("held-out access should fail closed")
