from copy import deepcopy
import json

import pytest

from scripts.run_derivative_crowding_blind_preflight import (
    assert_real_run_readiness,
    evaluate,
)
from scripts.validate_derivative_crowding_blind_preflight import (
    CONTRACT_PATH,
    validate,
)


def _contract():
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


def _record(index, symbol, *, eligible=True, reason="ELIGIBLE_REFERENCE_PLAN"):
    stages = _contract()["funnel"]["stages"]
    return {
        "episode_key": f"episode-{index}",
        "symbol": symbol,
        "episode_started_at": f"2026-01-{1 + index // 24:02d}T{index % 24:02d}:00:00Z",
        "terminal_at": f"2026-01-{1 + index // 24:02d}T{index % 24:02d}:05:00Z",
        "status": "ELIGIBLE_REFERENCE_PLAN" if eligible else "MSS_EXPIRED",
        "reason_code": reason,
        "reached_stages": stages if eligible else stages[:4],
        "reference_plan_count": int(eligible),
        "net_rr_1x": 1.8 if eligible else None,
        "net_rr_2x": 1.65 if eligible else None,
        "net_rr_3x": 1.5 if eligible else None,
        "observation_only": True,
        "outcomes_accessed": False,
    }


def _passing_population():
    symbols = [f"S{i:03d}" for i in range(1, 101)]
    dev_symbols = [symbols[i - 1] for i in (1, 2, 3, 4)]
    held_symbols = [symbols[i - 1] for i in (5, 10)]
    records = []
    for i in range(30):
        records.append(_record(i, dev_symbols[i % 4]))
    for i in range(20):
        records.append(_record(30 + i, held_symbols[i % 2]))
    records.append(_record(50, symbols[6], eligible=False, reason="NO_BREAK_BY_DEADLINE"))
    prefixes = [{"exact_match": True, "comparable_terminal_records": 1}] * 6
    return symbols, records, prefixes


def test_frozen_preflight_contract_is_valid():
    assert all(validate(_contract()).values())


def test_synthetic_runner_reconciles_and_passes_frozen_gates():
    symbols, records, prefixes = _passing_population()
    report = evaluate(records, _contract(), symbols, prefixes)
    assert report["status"] == "BLIND_PREFLIGHT_PASSED"
    assert report["terminal_episode_count"] == 51
    assert report["partitions"]["development"]["eligible_plans"] == 30
    assert report["partitions"]["held_out"]["eligible_plans"] == 20
    assert report["outcomes_accessed"] is False


def test_exact_redelivery_collapses_but_conflict_fails_closed():
    symbols, records, prefixes = _passing_population()
    report = evaluate([*records, deepcopy(records[0])], _contract(), symbols, prefixes)
    assert report["terminal_episode_count"] == 51
    conflict = deepcopy(records[0])
    conflict["reason_code"] = "CHANGED"
    with pytest.raises(ValueError, match="conflicting terminal records"):
        evaluate([*records, conflict], _contract(), symbols, prefixes)


def test_runner_rejects_future_leak_geometry_and_broken_funnel_prefix():
    symbols, records, prefixes = _passing_population()
    leaked = deepcopy(records)
    leaked[0]["outcomes_accessed"] = True
    with pytest.raises(ValueError, match="outcome-blind"):
        evaluate(leaked, _contract(), symbols, prefixes)
    broken = deepcopy(records)
    broken[0]["reached_stages"] = [_contract()["funnel"]["stages"][0], "MSS"]
    with pytest.raises(ValueError, match="exact non-empty funnel prefix"):
        evaluate(broken, _contract(), symbols, prefixes)
    inverted = deepcopy(records)
    inverted[0]["net_rr_2x"] = 2.0
    with pytest.raises(ValueError, match="non-increasing"):
        evaluate(inverted, _contract(), symbols, prefixes)


def test_readiness_lock_refuses_immature_attestation_and_accepts_complete_one():
    contract = _contract()
    attestation = {
        "minimum_contiguous_oi_panels": 8653,
        "minimum_raw_funding_settlements": 91,
        "minimum_candidate_volume_bars": 2017,
        "contiguous_live_hours": 24,
        "unresolved_gaps": 0,
        "sqlite_quick_check": "ok",
        "worker_status": "FRESH",
        "supervisor_status": "FRESH",
        "authority": "OBSERVATION_ONLY",
        "input_cutoff": "2026-10-27T14:00:00Z",
        "database_sha256": "abc123",
    }
    immature = deepcopy(attestation)
    immature["minimum_raw_funding_settlements"] = 8
    with pytest.raises(PermissionError, match="readiness-locked"):
        assert_real_run_readiness(immature, contract)
    assert_real_run_readiness(attestation, contract)


def test_failed_prefix_audit_blocks_preflight_without_opening_outcomes():
    symbols, records, prefixes = _passing_population()
    prefixes[0] = {"exact_match": False, "comparable_terminal_records": 1}
    report = evaluate(records, _contract(), symbols, prefixes)
    assert report["status"] == "BLIND_PREFLIGHT_BLOCKED"
    assert report["checks"]["prefix_invariance"] is False
    assert report["outcomes_accessed"] is False
