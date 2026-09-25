"""Validate the immutable EXP-0040 100-symbol funding cohort."""

from __future__ import annotations

import json
from pathlib import Path

try:
    from scripts.register_exp0038_funding_cohort import audit_csv, parse_utc, sha256
    from scripts.register_exp0040_funding_cohort import CONTRACT_PATH, DEFAULT_MANIFEST, ROOT, _population
except ModuleNotFoundError:
    from register_exp0038_funding_cohort import audit_csv, parse_utc, sha256
    from register_exp0040_funding_cohort import CONTRACT_PATH, DEFAULT_MANIFEST, ROOT, _population


def validate() -> dict:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
    development, held_out = _population(contract)
    assert manifest["status"] == "MATERIALIZED_VALID"
    assert manifest["authority"] == "RESEARCH_DATA_ONLY"
    assert manifest["contract_sha256"] == sha256(CONTRACT_PATH)
    assert manifest["selection"]["development_symbols"] == development
    assert manifest["selection"]["held_out_symbols"] == held_out
    assert manifest["selection"]["all_symbols"] == development + held_out
    assert set(manifest["datasets"]) == set(development + held_out)
    windows = contract["windows"]
    starts = {
        "DEVELOPMENT": parse_utc(windows["development_start_utc"]),
        "HELD_OUT": parse_utc(windows["held_out_start_utc"]),
    }
    end = parse_utc(windows["end_utc"])
    max_gap = int(windows["maximum_boundary_or_internal_gap_hours"])
    total_rows = 0
    for symbol in development + held_out:
        registered = manifest["datasets"][symbol]
        expected_partition = "DEVELOPMENT" if symbol in set(development) else "HELD_OUT"
        assert registered["partition"] == expected_partition
        path = ROOT / registered["path"]
        assert path.is_file()
        observed = audit_csv(path, starts[expected_partition], end, max_gap)
        assert observed["sha256"] == registered["sha256"]
        assert observed["rows"] == registered["rows"]
        assert observed["valid"] is True
        total_rows += observed["rows"]
    assert manifest["summary"]["symbols"] == 100
    assert manifest["summary"]["rows"] == total_rows
    assert manifest["outcomes_computed"] is False
    assert manifest["strategy_decisions_changed"] is False
    assert manifest["forward_shadow_changed"] is False
    assert manifest["production_authorized"] is False
    assert manifest["live_order_authorized"] is False
    assert contract["gates"]["outcome_replay_authorized_after_validation"] is False
    return {
        "status": "VALID",
        "symbols": 100,
        "rows": total_rows,
        "manifest_sha256": sha256(DEFAULT_MANIFEST),
        "outcomes_computed": False,
        "outcome_replay_authorized": False,
    }


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
