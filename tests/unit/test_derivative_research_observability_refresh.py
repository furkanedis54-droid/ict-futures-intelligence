from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import scripts.run_derivative_research_observability_refresh as refresh_module
from scripts.run_derivative_research_observability_refresh import (
    load_policy,
    refresh_once,
)


NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)


def _policy(tmp_path: Path) -> dict:
    regime_config = tmp_path / "regime-config.json"
    maturity_config = tmp_path / "maturity-config.json"
    regime_config.write_text("{}", encoding="utf-8")
    maturity_config.write_text("{}", encoding="utf-8")
    config = tmp_path / "refresh.json"
    config.write_text(json.dumps({
        "schema_version": 1,
        "policy_version": "derivative-research-observability-refresh-v1",
        "authority": "READ_ONLY_RESEARCH_OBSERVABILITY",
        "regime_config_path": regime_config.name,
        "maturity_config_path": maturity_config.name,
        "heartbeat_path": "heartbeat.json",
        "event_journal_path": "events.jsonl",
        "lock_path": "refresh.lock",
        "annotation_authorized": False,
        "outcomes_read": False,
        "strategy_decisions_changed": False,
        "runtime_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }), encoding="utf-8")
    return load_policy(tmp_path, config)


def test_refresh_runs_regime_before_maturity_and_attests_authority(
    tmp_path: Path, monkeypatch
) -> None:
    policy = _policy(tmp_path)
    order: list[str] = []
    monkeypatch.setattr(refresh_module, "load_regime_config", lambda _path: {
        "output_path": "regime.json"
    })
    monkeypatch.setattr(refresh_module, "build_regime_report", lambda _config: {
        "status": "UNAVAILABLE", "cutoff_at": NOW.isoformat()
    })
    monkeypatch.setattr(
        refresh_module,
        "write_regime_report",
        lambda _path, _report: order.append("regime"),
    )
    monkeypatch.setattr(refresh_module, "load_maturity_config", lambda _path: {
        "output_path": "maturity.json"
    })
    monkeypatch.setattr(refresh_module, "build_maturity_report", lambda _config: {
        "status": "COLLECTION_INCOMPLETE", "generated_at": NOW.isoformat()
    })
    monkeypatch.setattr(
        refresh_module,
        "write_maturity_report",
        lambda _path, _report: order.append("maturity"),
    )

    result = refresh_once(tmp_path, policy, now=NOW)

    assert result["status"] == "COMPLETE"
    assert order == ["regime", "maturity"]
    assert result["annotation_authorized"] is False
    assert result["outcomes_read"] is False
    assert result["real_orders"] is False
    assert json.loads(policy["heartbeat_path"].read_text(encoding="utf-8")) == result
    assert len(policy["event_journal_path"].read_text(encoding="utf-8").splitlines()) == 1


def test_refresh_failure_is_persisted_without_false_success(
    tmp_path: Path, monkeypatch
) -> None:
    policy = _policy(tmp_path)
    monkeypatch.setattr(refresh_module, "load_regime_config", lambda _path: {})
    monkeypatch.setattr(
        refresh_module,
        "build_regime_report",
        lambda _config: (_ for _ in ()).throw(ValueError("bad backup")),
    )

    result = refresh_once(tmp_path, policy, now=NOW)

    assert result["status"] == "FAILED"
    assert "bad backup" in result["error"]
    assert result["steps"] == {}
    assert result["strategy_decisions_changed"] is False


def test_policy_rejects_any_authority_expansion(tmp_path: Path) -> None:
    policy = _policy(tmp_path)
    config_path = tmp_path / "refresh.json"
    raw = json.loads(config_path.read_text(encoding="utf-8"))
    raw["real_orders"] = True
    config_path.write_text(json.dumps(raw), encoding="utf-8")

    try:
        load_policy(tmp_path, config_path)
    except ValueError as exc:
        assert "real_orders must be false" in str(exc)
    else:
        raise AssertionError("unsafe refresh policy was accepted")
