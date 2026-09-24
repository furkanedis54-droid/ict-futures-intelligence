import json
from copy import deepcopy
from pathlib import Path

from scripts.run_exp0038_multisymbol_blind_funnel import (
    _load_checkpoint,
    _write_checkpoint,
)
from scripts.validate_exp0038_multisymbol_blind_funnel import REPORT_PATH, evaluate


REPORT = json.loads(REPORT_PATH.read_text(encoding="utf-8"))


def test_committed_multisymbol_blind_report_reconciles_and_is_fail_closed() -> None:
    result = evaluate(deepcopy(REPORT))

    assert result["status"] == "MULTI_SYMBOL_BLIND_FUNNEL_COMPLETE"
    assert all(result["checks"].values())
    assert result["outcome_replay_authorized"] is False
    assert result["production_authorized"] is False


def test_validator_rejects_tampered_held_out_summary() -> None:
    report = deepcopy(REPORT)
    report["partitions"]["HELD_OUT"]["entry_funnel_counts"]["any_entry_fact"] -= 1

    result = evaluate(report)

    assert result["status"] == "MULTI_SYMBOL_BLIND_FUNNEL_INVALID"
    assert result["checks"]["held_out_summary_reconciles"] is False


def test_symbol_checkpoint_is_atomic_and_hash_scoped() -> None:
    directory = Path("artifacts/test-exp0038-multisymbol-checkpoint")
    path = directory / "btcusdt.json"
    try:
        _write_checkpoint(path, "key-v1", {"base_opportunities": 261})
        assert _load_checkpoint(path, "key-v1") == {"base_opportunities": 261}
        assert _load_checkpoint(path, "key-v2") is None
    finally:
        path.unlink(missing_ok=True)
