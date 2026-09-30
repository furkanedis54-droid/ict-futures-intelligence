from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from adapters.strategy_portfolio_registry import read_strategy_portfolio_registry
from core.domain.strategy_portfolio import validate_strategy_portfolio_registry


ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "configs/strategy/strategy_portfolio_registry_v1.json"


def _payload() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def test_frozen_registry_is_valid_and_grants_no_authority() -> None:
    report = read_strategy_portfolio_registry(ROOT)

    assert report["status"] == "VALID_OBSERVATION_ONLY"
    assert report["strategy_count"] == 7
    assert report["champion_strategy_id"] == "HTF_FROZEN_BASELINE_V1"
    assert report["role_counts"] == {
        "CHALLENGER": 1,
        "CHAMPION": 1,
        "RETIRED": 5,
    }
    assert report["active_challenger_families"] == {
        "ICT_DERIVATIVE_CROWDING_EXHAUSTION_REVERSAL": 1
    }
    assert report["edge_claim_authorized"] is False
    assert report["automatic_promotion"] is False
    assert report["changes_baseline"] is False
    assert report["real_order_submission"] is False


def test_duplicate_champion_or_active_family_challenger_fails_closed() -> None:
    payload = _payload()
    payload["strategies"][1]["role"] = "CHAMPION"
    with pytest.raises(ValueError, match="exactly one champion"):
        validate_strategy_portfolio_registry(payload)

    payload = _payload()
    extra = copy.deepcopy(payload["strategies"][1])
    extra["strategy_id"] = "SECOND_ACTIVE_DERIVATIVE_CHALLENGER"
    payload["strategies"].append(extra)
    with pytest.raises(ValueError, match="more than one active challenger"):
        validate_strategy_portfolio_registry(payload)


def test_retired_activity_or_authority_expansion_fails_closed() -> None:
    payload = _payload()
    payload["strategies"][2]["active_research"] = True
    with pytest.raises(ValueError, match="retired strategy cannot remain active"):
        validate_strategy_portfolio_registry(payload)

    payload = _payload()
    payload["authority"]["automatic_promotion"] = True
    with pytest.raises(ValueError, match="authority is unsafe"):
        validate_strategy_portfolio_registry(payload)


def test_missing_registry_adapter_returns_safe_invalid_report(tmp_path) -> None:
    report = read_strategy_portfolio_registry(tmp_path)

    assert report["status"] == "REPORT_MISSING_OR_INVALID"
    assert report["valid"] is False
    assert report["changes_strategy_decisions"] is False
    assert report["changes_baseline"] is False
    assert report["real_order_submission"] is False
