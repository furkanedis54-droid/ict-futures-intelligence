"""Validate the sealed EXP-0040 replay implementation without reading outcomes."""

from __future__ import annotations

import json
from pathlib import Path

try:
    from scripts.run_exp0040_oos_replay import DIRECTORY, REPORT_PATH, ROOT, sha256
except ModuleNotFoundError:
    from run_exp0040_oos_replay import DIRECTORY, REPORT_PATH, ROOT, sha256


IMPLEMENTATION_PATH = DIRECTORY / "oos_replay_implementation_v1.json"


def validate_implementation() -> dict:
    contract = json.loads(IMPLEMENTATION_PATH.read_text(encoding="utf-8"))
    assert contract["registered_before_real_outcome_access"] is True
    assert contract["synthetic_tests_only_before_seal"] is True
    assert contract["held_out_files_loaded_only_after_development_passes"] is True
    assert contract["immutability"]["report_write_once"] is True
    assert contract["authority"]["live_orders"] is False
    assert contract["authority"]["production"] is False
    for name, item in contract["source_pins"].items():
        path = ROOT / item["path"]
        assert path.is_file(), name
        assert sha256(path) == item["sha256"], name
    assert not REPORT_PATH.exists(), "real outcome report exists before the pre-outcome seal"
    return {"status": "VALID_PREOUTCOME_SEAL", "implementation_sha256": sha256(IMPLEMENTATION_PATH)}


if __name__ == "__main__":
    print(json.dumps(validate_implementation(), indent=2))
