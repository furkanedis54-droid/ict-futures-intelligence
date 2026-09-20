"""Validate one canonical USD-M 1H stream for causal HTF research."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path

from cli.main import load_candles
from data.aggregation import TimeframeAggregator
from scripts.run_pending_order_lifecycle_ablation import git_value, sha256


def implementation_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for relative in (
        "src/data/aggregation.py",
        "docs/HTF_DATA_SOURCE_DECISION.md",
        "scripts/run_htf_canonicalization_audit.py",
    ):
        digest.update(relative.encode())
        digest.update((root / relative).read_bytes())
    return digest.hexdigest()


def _prefix_invariant(aggregator, hourly, timeframe):
    full = aggregator.aggregate_candles(hourly, timeframe)
    cut = len(hourly) * 2 // 3
    prefix = aggregator.aggregate_candles(hourly[:cut], timeframe)
    full_prefix = [item for item in full if item.available_at <= hourly[cut - 1].available_at]
    return prefix == full_prefix


def markdown(payload):
    checks = "\n".join(
        f"- `{item['name']}`: **{'PASS' if item['passed'] else 'FAIL'}** — {item['details']}"
        for item in payload["checks"]
    )
    return f"""# EXP-0012 - HTF Canonicalization Audit

Status: **{payload['status']}**

## Checks

{checks}

## Derived coverage

- Canonical 1H rows: {payload['coverage']['hourly_rows']}
- Derived 4H rows: {payload['coverage']['four_hour_rows']}
- Derived Daily rows: {payload['coverage']['daily_rows']}
- Range: `{payload['coverage']['start']}` to `{payload['coverage']['end']}`

## Decision

{payload['interpretation']}

The independently downloaded native 4H stream remains quarantined evidence;
this audit reports no trading performance.
"""


def run(root: Path, manifest_path: Path):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    data = manifest["dataset"]
    path = root / data["hourly_path"]
    if sha256(path) != data["hourly_sha256"]:
        raise ValueError("canonical hourly dataset hash differs from registration")
    hourly = load_candles(path, symbol=data["symbol"], timeframe="1h")
    identities = [(item.symbol, item.timeframe, item.event_time) for item in hourly]
    duplicates = len(identities) - len(set(identities))
    gaps = [
        {"after": left.event_time.isoformat(), "before": right.event_time.isoformat()}
        for left, right in zip(hourly, hourly[1:])
        if right.event_time - left.event_time != timedelta(hours=1)
    ]
    aggregator = TimeframeAggregator()
    four_hour = aggregator.aggregate_candles(hourly, "4h")
    daily = aggregator.aggregate_candles(hourly, "1d")
    gate = manifest["coverage_gate"]
    prefix_4h = _prefix_invariant(aggregator, hourly, "4h")
    prefix_daily = _prefix_invariant(aggregator, hourly, "1d")
    checks = [
        {"name": "MINIMUM_1H_COVERAGE", "passed": len(hourly) >= gate["minimum_hourly_rows"], "details": f"observed={len(hourly)} required={gate['minimum_hourly_rows']}"},
        {"name": "MINIMUM_4H_COVERAGE", "passed": len(four_hour) >= gate["minimum_4h_rows"], "details": f"observed={len(four_hour)} required={gate['minimum_4h_rows']}"},
        {"name": "MINIMUM_DAILY_COVERAGE", "passed": len(daily) >= gate["minimum_daily_rows"], "details": f"observed={len(daily)} required={gate['minimum_daily_rows']}"},
        {"name": "ZERO_DUPLICATES", "passed": duplicates == 0, "details": f"duplicates={duplicates}"},
        {"name": "ZERO_HOURLY_GAPS", "passed": not gaps, "details": f"gaps={len(gaps)}"},
        {"name": "PREFIX_INVARIANCE_4H", "passed": prefix_4h, "details": f"passed={prefix_4h}"},
        {"name": "PREFIX_INVARIANCE_DAILY", "passed": prefix_daily, "details": f"passed={prefix_daily}"},
    ]
    ready = all(item["passed"] for item in checks)
    return {
        "experiment_id": manifest["experiment_id"],
        "status": "FOUNDATION_READY" if ready else "DATA_NOT_READY",
        "generated_at": datetime.now().astimezone().isoformat(),
        "checks": checks,
        "coverage": {
            "hourly_rows": len(hourly), "four_hour_rows": len(four_hour),
            "daily_rows": len(daily),
            "start": hourly[0].event_time.isoformat(),
            "end": hourly[-1].available_at.isoformat(),
        },
        "gap_records": gaps,
        "interpretation": (
            "The pinned USD-M 1H stream is admissible as the sole causal source for Daily/4H/1H swing research."
            if ready else "Canonical HTF data remains inadmissible; resolve failed checks before alpha implementation."
        ),
        "reproducibility": {
            "git_revision": git_value(root, "rev-parse", "HEAD"),
            "git_dirty": bool(git_value(root, "status", "--porcelain")),
            "implementation_sha256": implementation_hash(root),
            "hourly_sha256": sha256(path),
            "aggregation_policy_version": manifest["aggregation_policy"]["version"],
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", default="experiments/EXP-0012-htf-canonicalization/manifest.json")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    payload = run(root, manifest_path)
    (manifest_path.parent / "report.json").write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (manifest_path.parent / "report.md").write_text(markdown(payload), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
