"""Audit the complete experiment inventory and research search exposure."""

from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path


def evaluate(manifest_ids: set[str], ledger: dict) -> dict:
    records = []
    family_reports = []
    for family in ledger["selection_families"]:
        experiments = list(family["experiments"])
        records.extend(
            (item["experiment_id"], "SELECTION_FAMILY") for item in experiments
        )
        observed = [item for item in experiments if item["evidence_state"] == "OBSERVED"]
        planned_forward = [
            item for item in experiments
            if item["evidence_state"] == "PREREGISTERED_FORWARD"
        ]
        planned_blind = [
            item for item in experiments
            if item["evidence_state"] == "PREREGISTERED_OUTCOME_BLIND"
        ]
        family_reports.append({
            "family_id": family["family_id"],
            "experiments": [item["experiment_id"] for item in experiments],
            "observed_candidate_configurations": sum(
                int(item["candidate_configurations"]) for item in observed
            ),
            "observed_descriptive_questions": sum(
                int(item["descriptive_questions"]) for item in observed
            ),
            "planned_forward_candidate_configurations": sum(
                int(item["candidate_configurations"]) for item in planned_forward
            ),
            "planned_forward_descriptive_questions": sum(
                int(item["descriptive_questions"]) for item in planned_forward
            ),
            "planned_outcome_blind_candidate_configurations": sum(
                int(item["candidate_configurations"]) for item in planned_blind
            ),
            "planned_outcome_blind_descriptive_questions": sum(
                int(item["descriptive_questions"]) for item in planned_blind
            ),
            "independence_claimed": False,
        })
    records.extend(
        (item["experiment_id"], item["role"])
        for item in ledger["non_selection_experiments"]
    )
    counts = Counter(item[0] for item in records)
    classified = set(counts)
    duplicates = sorted(item for item, count in counts.items() if count != 1)
    unclassified = sorted(manifest_ids - classified)
    unknown = sorted(classified - manifest_ids)
    checks = {
        "every_manifest_classified": not unclassified,
        "no_duplicate_classifications": not duplicates,
        "no_unknown_experiment_ids": not unknown,
        "non_negative_trial_counts": all(
            item["candidate_configurations"] >= 0
            and item["descriptive_questions"] >= 0
            for family in ledger["selection_families"]
            for item in family["experiments"]
        ),
    }
    complete = all(checks.values())
    return {
        "schema_version": 1,
        "experiment_id": "EXP-0035",
        "status": (
            "SELECTION_RISK_ACCOUNTING_READY_PBO_DEFERRED"
            if complete else "TRIAL_LEDGER_INCOMPLETE"
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "manifest_count": len(manifest_ids),
        "classified_count": len(classified & manifest_ids),
        "unclassified_experiments": unclassified,
        "duplicate_classifications": duplicates,
        "unknown_experiment_ids": unknown,
        "families": family_reports,
        "totals": {
            "observed_candidate_configurations": sum(
                item["observed_candidate_configurations"] for item in family_reports
            ),
            "observed_descriptive_questions": sum(
                item["observed_descriptive_questions"] for item in family_reports
            ),
            "planned_forward_candidate_configurations": sum(
                item["planned_forward_candidate_configurations"]
                for item in family_reports
            ),
            "planned_forward_descriptive_questions": sum(
                item["planned_forward_descriptive_questions"]
                for item in family_reports
            ),
            "planned_outcome_blind_candidate_configurations": sum(
                item["planned_outcome_blind_candidate_configurations"]
                for item in family_reports
            ),
            "planned_outcome_blind_descriptive_questions": sum(
                item["planned_outcome_blind_descriptive_questions"]
                for item in family_reports
            ),
        },
        "checks": checks,
        "pbo_estimate": None,
        "pbo_deferred_reason": (
            "No validated, comparable strategy-by-time-block return matrix exists; "
            "counts are search-exposure accounting, not independent trials."
        ),
        "strategy_decisions_changed": False,
        "promotion_authorized": False,
    }


def markdown(report: dict) -> str:
    families = "\n".join(
        f"| `{item['family_id']}` | {item['observed_candidate_configurations']} | "
        f"{item['observed_descriptive_questions']} | "
        f"{item['planned_forward_descriptive_questions']} | "
        f"{item['planned_outcome_blind_candidate_configurations']} |"
        for item in report["families"]
    )
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'FAIL'}"
        for name, passed in report["checks"].items()
    )
    return f"""# EXP-0035 - Research Trial Ledger

Status: **{report['status']}**

- Classified manifests: {report['classified_count']} / {report['manifest_count']}
- Observed candidate configurations: {report['totals']['observed_candidate_configurations']}
- Observed descriptive questions: {report['totals']['observed_descriptive_questions']}
- Planned forward descriptive questions: {report['totals']['planned_forward_descriptive_questions']}
- Planned outcome-blind candidates: {report['totals']['planned_outcome_blind_candidate_configurations']}
- PBO estimate: **DEFERRED**
- Promotion authorized: **{report['promotion_authorized']}**

## Search-exposure families

| Family | Observed configurations | Observed questions | Planned forward questions | Planned blind candidates |
| --- | ---: | ---: | ---: | ---: |
{families}

## Integrity checks

{checks}

Counts preserve baselines, failures, and inconclusive trials. They are not
independent tests, p-values, calibrated probabilities, or evidence of edge.
PBO remains unavailable until a validated comparable return matrix exists.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0035-research-trial-ledger/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    ledger = json.loads((root / manifest["ledger_path"]).read_text(encoding="utf-8"))
    manifest_ids = {
        str(json.loads(path.read_text(encoding="utf-8"))["experiment_id"])
        for path in (root / "experiments").glob("*/manifest.json")
    }
    report = evaluate(manifest_ids, ledger)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(
        markdown(report), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0 if all(report["checks"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
