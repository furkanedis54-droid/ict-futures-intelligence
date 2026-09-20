"""Audit data readiness for the Daily/4H/1H swing redesign."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime
from pathlib import Path

from cli.main import load_candles
from data.aggregation import TimeframeAggregator
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "docs/HTF_SWING_PLAYBOOK.md",
        "docs/SIGNAL_DELIVERY_LIFECYCLE.md",
        "src/core/domain/opportunity.py",
        "src/engine/strategy/opportunity_lifecycle.py",
        "scripts/run_htf_swing_foundation_audit.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def markdown(payload):
    checks = "\n".join(
        f"- `{item['name']}`: **{'PASS' if item['passed'] else 'FAIL'}** — {item['details']}"
        for item in payload["checks"]
    )
    return f"""# EXP-0011 - HTF Swing Foundation Audit

Status: **{payload['status']}**

## Checks

{checks}

## Coverage

- 1H: {payload['coverage']['hourly_rows']} rows, {payload['coverage']['hourly_days']:.2f} days
- 4H native: {payload['coverage']['native_4h_rows']} rows
- 4H reconstructed: {payload['coverage']['reconstructed_4h_rows']} rows
- Daily reconstructed: {payload['coverage']['daily_rows']} rows
- Exact common 4H bars: {payload['coverage']['exact_common_4h_rows']}/{payload['coverage']['common_4h_rows']}

## Decision

{payload['interpretation']}

This audit intentionally reports no expectancy or profitability metric.
"""


def run(root: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = manifest["dataset"]
    hourly_path = root / data["hourly_path"]
    native_4h_path = root / data["native_4h_path"]
    if sha256(hourly_path) != data["hourly_sha256"]:
        raise ValueError("hourly dataset hash differs from registration")
    if sha256(native_4h_path) != data["native_4h_sha256"]:
        raise ValueError("native 4h dataset hash differs from registration")

    hourly = load_candles(hourly_path, symbol=data["symbol"], timeframe="1h")
    native_4h = load_candles(native_4h_path, symbol=data["symbol"], timeframe="4h")
    aggregator = TimeframeAggregator()
    reconstructed_4h = aggregator.aggregate_candles(hourly, "4h")
    daily = aggregator.aggregate_candles(hourly, "1d")
    native_by_time = {item.event_time: item for item in native_4h}
    common = [item for item in reconstructed_4h if item.event_time in native_by_time]
    exact = 0
    mismatches = []
    for item in common:
        native = native_by_time[item.event_time]
        matches = all(
            abs(left - right) <= 1e-8
            for left, right in zip(
                (item.open, item.high, item.low, item.close, item.volume),
                (native.open, native.high, native.low, native.close, native.volume),
            )
        ) and item.available_at == native.available_at
        if matches:
            exact += 1
        else:
            mismatches.append({
                "event_time": item.event_time.isoformat(),
                "derived_1h": {
                    "open": item.open, "high": item.high, "low": item.low,
                    "close": item.close, "volume": item.volume,
                },
                "native_4h": {
                    "open": native.open, "high": native.high, "low": native.low,
                    "close": native.close, "volume": native.volume,
                },
            })

    gate = manifest["coverage_gate"]
    venue_match = data["declared_research_venue"] == data["declared_live_venue"]
    checks = [
        {
            "name": "VENUE_MATCH",
            "passed": venue_match or not gate["require_research_live_venue_match"],
            "details": f"research={data['declared_research_venue']} live={data['declared_live_venue']}",
        },
        {
            "name": "MINIMUM_1H_COVERAGE",
            "passed": len(hourly) >= gate["minimum_hourly_rows"],
            "details": f"observed={len(hourly)} required={gate['minimum_hourly_rows']}",
        },
        {
            "name": "MINIMUM_4H_COVERAGE",
            "passed": len(reconstructed_4h) >= gate["minimum_4h_rows"],
            "details": f"observed={len(reconstructed_4h)} required={gate['minimum_4h_rows']}",
        },
        {
            "name": "MINIMUM_DAILY_COVERAGE",
            "passed": len(daily) >= gate["minimum_daily_rows"],
            "details": f"observed={len(daily)} required={gate['minimum_daily_rows']}",
        },
        {
            "name": "EXACT_1H_TO_4H_OVERLAP",
            "passed": bool(common) and exact == len(common),
            "details": f"exact={exact} common={len(common)}",
        },
    ]
    ready = all(item["passed"] for item in checks)
    days = (
        (hourly[-1].available_at - hourly[0].event_time).total_seconds() / 86400
        if hourly else 0.0
    )
    if ready:
        interpretation = "The foundation is ready for HTF alpha implementation."
    elif (
        venue_match
        and len(hourly) >= gate["minimum_hourly_rows"]
        and len(reconstructed_4h) >= gate["minimum_4h_rows"]
        and len(daily) >= gate["minimum_daily_rows"]
        and mismatches
    ):
        interpretation = (
            "Coverage and venue checks pass, but the independently downloaded native 4H "
            "stream contradicts its constituent 1H bars. EXP-0011 remains failed; quarantine "
            "native HTF data and validate a separately preregistered canonical-1H policy."
        )
    else:
        interpretation = (
            "HTF performance research is not yet admissible. Resolve failed venue, coverage "
            "or reconstruction checks before alpha coding."
        )
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "FOUNDATION_READY" if ready else "DATA_NOT_READY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "checks": checks,
        "coverage": {
            "hourly_rows": len(hourly),
            "hourly_days": days,
            "native_4h_rows": len(native_4h),
            "reconstructed_4h_rows": len(reconstructed_4h),
            "daily_rows": len(daily),
            "common_4h_rows": len(common),
            "exact_common_4h_rows": exact,
            "native_4h_mismatches": mismatches,
        },
        "interpretation": interpretation,
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "implementation_sha256": implementation_hash(root),
            "hourly_sha256": sha256(hourly_path),
            "native_4h_sha256": sha256(native_4h_path),
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0011-htf-swing-foundation/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
