from copy import deepcopy

from scripts.run_exp0041_development_postmortem import analyze


CONTRACT = {
    "required_source_decision": "INCONCLUSIVE",
    "required_held_out_accessed": False,
    "source_sha256": "fixed",
    "terminal_decision": "CLOSE_EXP0040_SPECIFICATION_NO_RESCUE",
    "next_research_boundary": "new untouched evidence required",
}


def source():
    return {
        "decision": "INCONCLUSIVE",
        "held_out_accessed": False,
        "development_oos": {
            "passes_all_gates": False,
            "exclusions": {},
            "summary": {
                "trade_count": 40, "effective_sample_size": 30,
                "symbol_count": 10, "maximum_single_symbol_share": 0.2,
                "mean_net_r_1x": -0.1, "mean_net_r_2x": -0.2,
                "mean_net_r_3x": -0.3, "mean_net_r_2x_lower_95": -0.5,
                "one_sided_p_value": 0.8, "profit_factor_2x": 0.7,
                "max_drawdown_2x_r": 12, "exit_reasons": {"STOP": 30, "TARGET": 10},
            },
        },
    }


def test_postmortem_attributes_failure_without_rescue():
    report = analyze(source(), CONTRACT)
    assert all(report["checks"].values())
    assert report["terminal_decision"] == "CLOSE_EXP0040_SPECIFICATION_NO_RESCUE"
    assert report["subgroup_mining_performed"] is False
    assert report["challenger_nominated"] is False


def test_postmortem_fails_closed_on_held_out_or_exclusions():
    held = deepcopy(source()); held["held_out_accessed"] = True
    excluded = deepcopy(source()); excluded["development_oos"]["exclusions"] = {"DATA_UNAVAILABLE": 1}
    for value in (held, excluded):
        try:
            analyze(value, CONTRACT)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid source must fail closed")
