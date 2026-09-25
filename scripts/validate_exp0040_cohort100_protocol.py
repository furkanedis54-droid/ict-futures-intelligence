"""Validate EXP-0040's 100-symbol blind report and protocol-v2 seal."""

from __future__ import annotations

from hashlib import sha256 as digest
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "experiments/EXP-0040-mi01-mechanism-identity-charter"
CONTRACT = DIRECTORY / "cohort_100_blind_contract_v1.json"
REPORT = DIRECTORY / "cohort_100_blind_report_v1.json"
PROTOCOL = DIRECTORY / "oos_protocol_v2.json"
FORBIDDEN = {"pnl", "return", "returns", "win_rate", "profit_factor", "expectancy", "mfe", "mae"}


def sha256(path: Path) -> str:
    value = digest()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def _keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key.lower()
            yield from _keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _keys(child)


def validate() -> dict:
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    development = contract["development_symbols"]
    held_out = contract["held_out_symbols"]
    assert len(development) == len(set(development)) == 80
    assert len(held_out) == len(set(held_out)) == 20
    assert set(development).isdisjoint(held_out)
    assert contract["partition_rule"]["uses_price_results"] is False
    assert contract["partition_rule"]["uses_candidate_counts"] is False
    assert report["status"] == "READY_FOR_PROTOCOL_V2"
    assert report["counts_only"] is True
    assert report["price_results_accessed"] is False
    assert not (set(_keys(report)) & FORBIDDEN)
    assert report["aggregate"]["plans"] == sum(item["plans"] for item in report["symbols"])
    assert report["aggregate"]["plans"] == sum(report["aggregate"]["lifecycles"].values())
    assert all(report["sample_preflight"]["checks"].values())
    assert report["sample_preflight"]["development_oos_confirmations"] == 68
    assert report["sample_preflight"]["held_out_confirmations"] == 144
    assert report["aggregate"]["distinct_plan_timestamps"] == 1248
    assert report["aggregate"]["median_interarrival_hours"] == 8.0
    assert protocol["status"] == "FROZEN_OUTCOMES_CLOSED_FUNDING_READY_AWAITING_REPLAY_IMPLEMENTATION"
    for pin in protocol["source_pins"].values():
        assert sha256(ROOT / pin["path"]) == pin["sha256"]
    assert protocol["sample_preflight"]["price_results_accessed"] is False
    assert protocol["funding_dependency"]["currently_materialized_for_exact_population"] is True
    assert protocol["funding_dependency"]["validated_symbol_count"] == 100
    assert protocol["funding_dependency"]["validated_row_count"] == 116928
    assert protocol["sequential_access"]["held_out_files_loaded_only_if_development_passes_every_gate"] is True
    assert protocol["outcome_replay_authorized_after_validation"] is False
    assert protocol["next_gate"] == "EXP0040_REPLAY_IMPLEMENTATION_PREOUTCOME"
    return {
        "status": "VALID_FUNDING_READY_OUTCOMES_CLOSED",
        "development_oos_confirmations": 68,
        "held_out_confirmations": 144,
        "price_results_accessed": False,
        "protocol_sha256": sha256(PROTOCOL),
        "next_gate": protocol["next_gate"],
    }


if __name__ == "__main__":
    print(json.dumps(validate(), indent=2))
