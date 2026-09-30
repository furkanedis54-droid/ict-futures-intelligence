"""Read-only adapter for the frozen strategy portfolio registry."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.domain.strategy_portfolio import validate_strategy_portfolio_registry


REGISTRY_PATH = "configs/strategy/strategy_portfolio_registry_v1.json"


def read_strategy_portfolio_registry(root: Path) -> dict[str, Any]:
    try:
        payload = json.loads((root / REGISTRY_PATH).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("strategy portfolio registry must contain an object")
        summary = validate_strategy_portfolio_registry(payload)
        return {
            "schema_version": 1,
            **summary,
            "registry_version": payload.get("registry_version"),
            "strategies": payload["strategies"],
            "authority": "READ_ONLY_GOVERNANCE_AUDIT",
            "changes_strategy_decisions": False,
            "changes_baseline": False,
            "real_order_submission": False,
        }
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
        return {
            "schema_version": 1,
            "status": "REPORT_MISSING_OR_INVALID",
            "valid": False,
            "reason": type(exc).__name__,
            "authority": "READ_ONLY_GOVERNANCE_AUDIT",
            "changes_strategy_decisions": False,
            "changes_baseline": False,
            "real_order_submission": False,
        }
