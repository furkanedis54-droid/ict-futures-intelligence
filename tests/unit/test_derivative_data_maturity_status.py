from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

from adapters.derivative_data_maturity_status import (
    read_derivative_data_maturity_status,
)


NOW = datetime(2026, 10, 1, tzinfo=timezone.utc)


def _write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _root(tmp_path: Path, *, maturity_age_hours: int = 1) -> Path:
    _write(tmp_path / "configs/operations/derivative_data_maturity_review_v1.json", {
        "authority": "READ_ONLY_OUTCOME_BLIND_PROJECTION",
        "output_path": "artifacts/maturity.json",
        "refresh_heartbeat_path": "artifacts/refresh.json",
        "maximum_status_age_seconds": 7200,
    })
    _write(tmp_path / "configs/operations/derivative_regime_summary_v1.json", {
        "authority": "OUTCOME_INDEPENDENT_SCOPE_DESCRIPTION_ONLY",
        "output_path": "artifacts/regime.json",
        "maximum_status_age_seconds": 7200,
    })
    generated_at = (NOW - timedelta(hours=maturity_age_hours)).isoformat()
    _write(tmp_path / "artifacts/maturity.json", {
        "schema_version": 1,
        "generated_at": generated_at,
        "status": "COLLECTION_INCOMPLETE",
        "lanes": {
            "collection_maturity": {"complete": False, "requirements": {}},
            "data_integrity": {"safe": True},
            "regime_representation": {"status": "NOT_EVALUATED"},
            "research_authority": {"safe": True},
        },
        "annotation_authorized": False,
        "annotation_rows_read": False,
        "outcomes_read": False,
        "strategy_decisions_changed": False,
        "runtime_changed": False,
        "paper_orders": False,
        "real_orders": False,
    })
    _write(tmp_path / "artifacts/regime.json", {
        "schema_version": 1,
        "cutoff_at": generated_at,
        "status": "UNAVAILABLE",
        "reason": "INSUFFICIENT_CONTIGUOUS_COMPLETE_DAYS",
        "summary": {"latest_contiguous_day_count": 3},
        "outcome_independent": True,
        "definitions_frozen": True,
        "outcomes_read": False,
        "strategy_candidates_read": False,
    })
    _write(tmp_path / "artifacts/refresh.json", {
        "schema_version": 1,
        "generated_at": generated_at,
        "status": "COMPLETE",
        "steps": {},
        "error": None,
        "authority": "READ_ONLY_RESEARCH_OBSERVABILITY",
        "annotation_authorized": False,
        "outcomes_read": False,
        "strategy_decisions_changed": False,
        "runtime_changed": False,
        "paper_orders": False,
        "real_orders": False,
    })
    return tmp_path


def test_natural_warmup_is_visible_without_operational_attention(tmp_path: Path) -> None:
    result = read_derivative_data_maturity_status(_root(tmp_path), now=NOW)
    assert result["status"] == "COLLECTION_INCOMPLETE"
    assert result["fresh"] is True
    assert result["attention_required"] is False
    assert result["refresh"]["status"] == "COMPLETE"
    assert result["regime_scope_preview"]["status"] == "UNAVAILABLE"
    assert result["annotation_authorized"] is False
    assert result["order_authority"] is False


def test_stale_or_unsafe_evidence_fails_closed(tmp_path: Path) -> None:
    root = _root(tmp_path, maturity_age_hours=3)
    stale = read_derivative_data_maturity_status(root, now=NOW)
    assert stale["fresh"] is False
    assert stale["attention_required"] is True

    maturity_path = root / "artifacts/maturity.json"
    maturity = json.loads(maturity_path.read_text(encoding="utf-8"))
    maturity["outcomes_read"] = True
    _write(maturity_path, maturity)
    invalid = read_derivative_data_maturity_status(root, now=NOW)
    assert invalid["status"] == "REPORT_MISSING_OR_INVALID"
    assert invalid["attention_required"] is True


def test_failed_refresh_requests_immediate_attention(tmp_path: Path) -> None:
    root = _root(tmp_path)
    refresh_path = root / "artifacts/refresh.json"
    refresh = json.loads(refresh_path.read_text(encoding="utf-8"))
    refresh["status"] = "FAILED"
    refresh["error"] = "ValueError: simulated"
    _write(refresh_path, refresh)

    result = read_derivative_data_maturity_status(root, now=NOW)

    assert result["status"] == "COLLECTION_INCOMPLETE"
    assert result["fresh"] is False
    assert result["attention_required"] is True
    assert result["refresh"]["error"] == "ValueError: simulated"
