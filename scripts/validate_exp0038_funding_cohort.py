"""Validate the immutable EXP-0038 historical funding cohort."""

from __future__ import annotations

import json
from pathlib import Path

try:
    from scripts.register_exp0038_funding_cohort import (
        ROOT,
        CONTRACT_PATH,
        DEFAULT_MANIFEST,
        audit_csv,
        parse_utc,
        sha256,
    )
except ModuleNotFoundError:
    from register_exp0038_funding_cohort import (
        ROOT,
        CONTRACT_PATH,
        DEFAULT_MANIFEST,
        audit_csv,
        parse_utc,
        sha256,
    )


def validate() -> dict:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    manifest = json.loads(DEFAULT_MANIFEST.read_text(encoding="utf-8"))
    minute_manifest = json.loads(
        (ROOT / "experiments/EXP-0038-trader-intraday-playbook-specification/minute_cohort_manifest_v1.json").read_text(encoding="utf-8")
    )
    assert manifest["status"] == "MATERIALIZED_VALID"
    assert manifest["authority"] == "RESEARCH_DATA_ONLY"
    assert manifest["contract_sha256"] == sha256(CONTRACT_PATH)
    symbols = contract["selection"]["symbols"]
    assert symbols == minute_manifest["selection"]["symbols"]
    assert set(manifest["datasets"]) == set(symbols)
    start = parse_utc(contract["window"]["start_utc"])
    end = parse_utc(contract["window"]["end_utc"])
    max_gap = int(contract["window"]["maximum_boundary_or_internal_gap_hours"])
    for symbol in symbols:
        registered = manifest["datasets"][symbol]
        path = ROOT / registered["path"]
        assert path.is_file()
        observed = audit_csv(path, start, end, max_gap)
        assert observed["sha256"] == registered["sha256"]
        assert observed["rows"] == registered["rows"]
        assert observed["valid"] is True
    assert manifest["outcomes_computed"] is False
    assert manifest["strategy_decisions_changed"] is False
    assert manifest["forward_shadow_changed"] is False
    assert manifest["production_authorized"] is False
    return {
        "status": "VALID",
        "symbols": len(symbols),
        "rows": sum(item["rows"] for item in manifest["datasets"].values()),
        "manifest_sha256": sha256(DEFAULT_MANIFEST),
    }


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
