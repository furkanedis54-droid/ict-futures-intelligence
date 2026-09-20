"""Run the offline EXP-0031 venue-reconciliation contract matrix."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from core.domain import (
    ReconciliationDisposition,
    ReconciliationReason,
    VenueOrderStatus,
    VenueOrderUpdate,
    VenueUpdateSource,
)
from execution import VenueOrderReconciler


START = datetime(2026, 9, 21, tzinfo=timezone.utc)


def _update(sequence, status, cumulative=0.0, *, source=VenueUpdateSource.STREAM, event_id=None):
    return VenueOrderUpdate(
        event_id=event_id or f"event-{sequence}",
        client_order_id="exp0031-client-order",
        venue_order_id="demo-venue-order",
        venue_sequence=sequence,
        status=status,
        requested_quantity=10.0,
        cumulative_filled_quantity=cumulative,
        average_fill_price=100.0 if cumulative else None,
        venue_event_at=START + timedelta(seconds=sequence),
        received_at=START + timedelta(seconds=sequence, milliseconds=10),
        source=source,
    )


def run(manifest: dict) -> dict:
    reconciler = VenueOrderReconciler(
        acknowledgement_timeout=timedelta(
            seconds=manifest["acknowledgement_timeout_seconds"]
        ),
        policy_version=manifest["policy_version"],
    )
    initial = reconciler.submitted("exp0031-client-order", 10.0, START)
    ack = reconciler.apply(initial, _update(1, VenueOrderStatus.ACKNOWLEDGED))
    partial = reconciler.apply(
        ack.state, _update(2, VenueOrderStatus.PARTIALLY_FILLED, 4.0)
    )
    canceled = reconciler.apply(
        partial.state, _update(3, VenueOrderStatus.CANCELED, 4.0)
    )
    duplicate = reconciler.apply(ack.state, _update(1, VenueOrderStatus.ACKNOWLEDGED))
    gap = reconciler.apply(ack.state, _update(3, VenueOrderStatus.CANCELED, 4.0))
    snapshot = reconciler.apply(
        ack.state,
        _update(
            3, VenueOrderStatus.CANCELED, 4.0,
            source=VenueUpdateSource.SNAPSHOT, event_id="snapshot-3",
        ),
    )
    rejected = reconciler.apply(initial, _update(1, VenueOrderStatus.REJECTED))
    timed_out = reconciler.check_acknowledgement_timeout(
        initial, START + timedelta(seconds=5)
    )
    filled = reconciler.apply(
        ack.state, _update(2, VenueOrderStatus.FILLED, 10.0)
    )
    reopened = reconciler.apply(
        filled.state, _update(3, VenueOrderStatus.ACKNOWLEDGED)
    )
    regression = reconciler.apply(
        partial.state, _update(3, VenueOrderStatus.PARTIALLY_FILLED, 3.0)
    )
    checks = {
        "acknowledgement": ack.disposition is ReconciliationDisposition.APPLIED,
        "partial_fill_then_cancel": canceled.state.status is VenueOrderStatus.CANCELED,
        "rejection": rejected.state.status is VenueOrderStatus.REJECTED,
        "acknowledgement_timeout_query_only": (
            timed_out.reason_code is ReconciliationReason.ACK_TIMEOUT_QUERY_ONLY
            and not timed_out.resubmit_allowed
        ),
        "duplicate_event_suppression": duplicate.reason_code is ReconciliationReason.DUPLICATE_EVENT,
        "out_of_order_gap_query": gap.reason_code is ReconciliationReason.SEQUENCE_GAP,
        "reconnect_snapshot_recovery": snapshot.reason_code is ReconciliationReason.SNAPSHOT_GAP_RECOVERED,
        "terminal_reopen_conflict": reopened.reason_code is ReconciliationReason.INVALID_TRANSITION,
        "fill_regression_conflict": regression.reason_code is ReconciliationReason.FILL_REGRESSION,
    }
    return {
        "schema_version": 1,
        "experiment_id": manifest["experiment_id"],
        "status": (
            "CONTRACT_READY_AWAITING_DEMO_AUTHORIZATION"
            if all(checks.values())
            else "CONTRACT_FAILED"
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "external_requests": 0,
        "orders_submitted": 0,
        "blind_resubmissions": 0,
        "production_credentials_used": False,
        "demo_activation_gate_passed": False,
        "active_trading_authority_changed": False,
    }


def markdown(report: dict) -> str:
    checks = "\n".join(
        f"- `{name}`: {'PASS' if passed else 'FAIL'}"
        for name, passed in report["checks"].items()
    )
    return f"""# EXP-0031 - Demo Venue Reconciliation

Status: **{report['status']}**

## Offline contract checks

{checks}

- External requests: {report['external_requests']}
- Orders submitted: {report['orders_submitted']}
- Blind resubmissions: {report['blind_resubmissions']}
- Production credentials used: {report['production_credentials_used']}
- Demo activation gate passed: {report['demo_activation_gate_passed']}

The pure reconciliation contract is ready. Actual demo acknowledgement and
fill evidence still requires explicit demo credentials and authorization. This
experiment grants no Telegram, production-order, or live-trading authority.
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--manifest",
        default="experiments/EXP-0031-demo-venue-reconciliation/manifest.json",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / args.manifest
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    report = run(manifest)
    (manifest_path.parent / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (manifest_path.parent / "report.md").write_text(
        markdown(report), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0 if report["status"] != "CONTRACT_FAILED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
