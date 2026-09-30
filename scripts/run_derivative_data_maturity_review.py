"""Build the read-only pre-annotation derivative data-maturity projection."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.derivative_data_maturity import evaluate_data_maturity
from scripts.prepare_derivative_crowding_launch_manifest import build_launch_manifest


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs" / "operations" / "derivative_data_maturity_review_v1.json"


def _resolve(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("unexpected maturity review schema_version")
    if payload.get("policy_id") != "DERIVATIVE_DATA_MATURITY_REVIEW_V1":
        raise ValueError("unexpected maturity review policy_id")
    if payload.get("authority") != "READ_ONLY_OUTCOME_BLIND_PROJECTION":
        raise ValueError("maturity review must remain read only")
    for field in (
        "annotation_authorized",
        "annotation_rows_read",
        "outcomes_read",
        "strategy_decisions_changed",
        "runtime_changed",
        "paper_orders",
        "real_orders",
    ):
        if payload.get(field) is not False:
            raise ValueError(f"{field} must be false")
    return payload


def build_report(config: dict[str, Any]) -> dict[str, Any]:
    checkpoint = json.loads(
        _resolve(config["readiness_checkpoint_path"]).read_text(encoding="utf-8")
    )
    regime_path = config.get("regime_summary_path")
    resolved_regime = _resolve(regime_path) if regime_path else None
    regime_summary = (
        json.loads(resolved_regime.read_text(encoding="utf-8"))
        if resolved_regime is not None and resolved_regime.is_file()
        else None
    )
    return evaluate_data_maturity(
        checkpoint=checkpoint,
        launch_report=build_launch_manifest(ROOT),
        regime_summary=regime_summary,
        requirements=config["requirements"],
        generated_at=datetime.now(timezone.utc),
    )


def write_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def main() -> int:
    config = load_config()
    report = build_report(config)
    write_report(_resolve(config["output_path"]), report)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
