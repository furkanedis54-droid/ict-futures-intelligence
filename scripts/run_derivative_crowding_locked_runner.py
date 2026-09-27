"""Readiness-locked end-to-end derivative-crowding blind runner.

The runner performs no work at import time and grants no trading authority.
Real snapshot loading remains downstream of the frozen readiness check owned by
``run_write_once_preflight``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
from pathlib import Path
from typing import Any, Callable, Sequence

from adapters.derivatives_sidecar_snapshot import (
    DerivativesSidecarSnapshot,
    SnapshotResourceLimits,
    load_cutoff_snapshot,
)
from features.derivative_crowding_cohort import (
    CohortCrowdingOrchestration,
    orchestrate_crowding_cohort,
)
from scripts.derivative_crowding_blind_adapter import (
    BlindRecordBatch,
    cohort_orchestration_to_blind_batch,
    run_write_once_preflight,
)


POLICY_PATH = Path(__file__).resolve().parents[1] / "docs" / "DERIVATIVE_CROWDING_RUNNER_V1.json"
ROOT = Path(__file__).resolve().parents[1]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return _utc(parsed, "timestamp")


def load_runner_policy() -> dict[str, Any]:
    return json.loads(POLICY_PATH.read_text(encoding="utf-8"))


def validate_runner_policy(
    policy: dict[str, Any],
    contract: dict[str, Any],
) -> None:
    canonical = load_runner_policy()
    if policy != canonical:
        raise ValueError("runner requires the canonical frozen policy")
    prefix = policy["prefix_cutoffs"]
    resources = policy["resource_limits"]
    expected_prefixes = len(contract["prefix_audit"]["symbols"]) * len(
        contract["prefix_audit"]["cutoff_fractions"]
    )
    valid = (
        policy["schema_version"] == 1
        and prefix["basis"] == "TERMINAL_NEAREST_RANK_PER_SYMBOL"
        and prefix["ordering"] == ["terminal_at", "episode_key"]
        and prefix["rank_rule"]
        == "CEILING_OF_FRACTION_TIMES_TERMINAL_COUNT_ONE_BASED"
        and prefix["cutoff_inclusive"] is True
        and prefix["outcomes_used"] is False
        and resources["maximum_symbols_per_full_snapshot"]
        == contract["population"]["registered_symbols"]
        and resources["maximum_symbols_per_prefix_snapshot"] == 1
        and resources["maximum_prefix_recomputations"] == expected_prefixes
        and resources["execution_order"] == "SERIAL_DETERMINISTIC"
        and policy["atomicity"]["partial_report_on_failure"] is False
    )
    if not valid:
        raise ValueError("runner policy conflicts with the frozen preflight contract")


def load_frozen_registration_order(contract: dict[str, Any]) -> tuple[str, ...]:
    pin = contract["source_pins"]["cohort"]
    path = ROOT / pin["path"]
    if _sha256(path) != pin["sha256"]:
        raise ValueError("frozen cohort manifest hash mismatch")
    manifest = json.loads(path.read_text(encoding="utf-8"))
    order = tuple(manifest["selection"]["symbols_in_registration_rank_order"])
    if (
        len(order) != contract["population"]["registered_symbols"]
        or len(order) != len(set(order))
    ):
        raise ValueError("frozen cohort manifest registration order is invalid")
    return order


def resource_limits_from_policy(
    policy: dict[str, Any],
    *,
    prefix: bool,
) -> SnapshotResourceLimits:
    resources = policy["resource_limits"]
    return SnapshotResourceLimits(
        maximum_database_bytes=resources["maximum_database_bytes"],
        maximum_symbols=(
            resources["maximum_symbols_per_prefix_snapshot"]
            if prefix
            else resources["maximum_symbols_per_full_snapshot"]
        ),
        maximum_klines=resources["maximum_klines"],
        maximum_open_interest=resources["maximum_open_interest"],
        maximum_premiums=resources["maximum_premiums"],
        maximum_funding=resources["maximum_funding"],
        maximum_instruments=resources["maximum_instruments"],
        maximum_total_facts=resources["maximum_total_facts"],
    )


def derive_terminal_rank_prefix_cutoffs(
    records: Sequence[dict[str, Any]],
    contract: dict[str, Any],
    policy: dict[str, Any],
) -> tuple[tuple[str, float, datetime], ...]:
    """Freeze each prefix at a nearest-rank terminal available in the full run."""
    validate_runner_policy(policy, contract)
    cutoffs = []
    for symbol in contract["prefix_audit"]["symbols"]:
        terminals = sorted(
            (
                (_time(item["terminal_at"]), str(item["episode_key"]))
                for item in records
                if item["symbol"] == symbol
            ),
            key=lambda item: (item[0], item[1]),
        )
        if len(terminals) < policy["prefix_cutoffs"][
            "minimum_full_run_terminal_records_per_audit_symbol"
        ]:
            raise ValueError("audit symbol has no comparable terminal record")
        for raw_fraction in contract["prefix_audit"]["cutoff_fractions"]:
            fraction = Decimal(str(raw_fraction))
            rank = int(
                (fraction * Decimal(len(terminals))).to_integral_value(
                    rounding=ROUND_CEILING
                )
            )
            cutoffs.append((symbol, float(fraction), terminals[rank - 1][0]))
    return tuple(sorted(cutoffs, key=lambda item: (item[0], item[1])))


def snapshot_fact_counts(snapshot: DerivativesSidecarSnapshot) -> dict[str, int]:
    counts = {
        "klines": len(snapshot.klines),
        "open_interest": len(snapshot.open_interest),
        "premiums": len(snapshot.premiums),
        "funding": len(snapshot.funding),
        "instruments": len(snapshot.instruments),
    }
    counts["total"] = sum(counts.values())
    return counts


SnapshotLoader = Callable[..., DerivativesSidecarSnapshot]
CohortRunner = Callable[..., CohortCrowdingOrchestration]


def run_locked_end_to_end(
    *,
    output_path: Path,
    database_path: str | Path,
    full_cutoff_at: datetime,
    registration_order: Sequence[str],
    contract: dict[str, Any],
    policy: dict[str, Any],
    readiness_attestation: dict[str, Any] | None = None,
    synthetic: bool = False,
    snapshot_loader: SnapshotLoader = load_cutoff_snapshot,
    cohort_runner: CohortRunner = orchestrate_crowding_cohort,
) -> dict[str, Any]:
    """Run the atomic full/prefix pipeline behind the existing readiness lock."""
    validate_runner_policy(policy, contract)
    full_cutoff_at = _utc(full_cutoff_at, "full_cutoff_at")
    order = tuple(registration_order)
    frozen_order = load_frozen_registration_order(contract)
    if order != frozen_order:
        raise ValueError("registration order conflicts with the frozen cohort manifest")
    state: dict[str, Any] = {"prefix_runs": []}

    def load_snapshot(*, cutoff_at: datetime, cohort: tuple[str, ...], prefix: bool):
        snapshot = snapshot_loader(
            database_path,
            cutoff_at=cutoff_at,
            cohort=cohort,
            resource_limits=resource_limits_from_policy(policy, prefix=prefix),
        )
        if _utc(snapshot.cutoff_at, "snapshot.cutoff_at") != cutoff_at:
            raise ValueError("snapshot loader returned a conflicting cutoff")
        if tuple(snapshot.cohort) != cohort:
            raise ValueError("snapshot loader returned conflicting cohort membership")
        if getattr(snapshot, "observation_only", True) is not True:
            raise ValueError("snapshot loader crossed the observation-only boundary")
        if not isinstance(snapshot.database_sha256, str) or len(snapshot.database_sha256) != 64:
            raise ValueError("snapshot loader returned an invalid database identity")
        return snapshot

    def record_loader() -> BlindRecordBatch:
        if not synthetic:
            assert readiness_attestation is not None
            attested_cutoff = _time(str(readiness_attestation["input_cutoff"]))
            if attested_cutoff != full_cutoff_at:
                raise ValueError("requested full cutoff conflicts with readiness attestation")
        snapshot = load_snapshot(cutoff_at=full_cutoff_at, cohort=order, prefix=False)
        orchestration = cohort_runner(
            snapshot,
            registration_order=order,
        )
        batch = cohort_orchestration_to_blind_batch(
            orchestration,
            contract,
            database_sha256=snapshot.database_sha256,
        )
        state["full_database_sha256"] = snapshot.database_sha256
        state["full_snapshot_fact_counts"] = snapshot_fact_counts(snapshot)
        state["full_batch"] = batch
        return batch

    def prefix_loader(records: Sequence[dict[str, Any]]):
        if "full_batch" not in state:
            raise RuntimeError("prefix loading requires a complete full batch")
        planned = derive_terminal_rank_prefix_cutoffs(records, contract, policy)
        expected = policy["resource_limits"]["maximum_prefix_recomputations"]
        if len(planned) != expected:
            raise ValueError("prefix plan does not match the frozen recomputation count")
        runs = []
        evidence = []
        for symbol, fraction, cutoff_at in planned:
            snapshot = load_snapshot(
                cutoff_at=cutoff_at,
                cohort=(symbol,),
                prefix=True,
            )
            if snapshot.database_sha256 != state["full_database_sha256"]:
                raise ValueError("prefix snapshot database hash conflicts with full snapshot")
            orchestration = cohort_runner(
                snapshot,
                registration_order=(symbol,),
            )
            batch = cohort_orchestration_to_blind_batch(
                orchestration,
                contract,
                database_sha256=snapshot.database_sha256,
            )
            runs.append(
                {
                    "symbol": symbol,
                    "fraction": fraction,
                    "cutoff": cutoff_at.isoformat(),
                    "records": batch.records,
                }
            )
            evidence.append(
                {
                    "symbol": symbol,
                    "fraction": fraction,
                    "cutoff": cutoff_at.isoformat(),
                    "fact_counts": snapshot_fact_counts(snapshot),
                    "terminal_episode_count": len(batch.terminal_episode_keys),
                    "active_episode_count": len(batch.active_episode_keys),
                }
            )
        state["prefix_runs"] = evidence
        return tuple(runs)

    def report_metadata() -> dict[str, Any]:
        if len(state["prefix_runs"]) != policy["resource_limits"][
            "maximum_prefix_recomputations"
        ]:
            raise RuntimeError("runner evidence is incomplete before report write")
        return {
            "policy_id": policy["policy_id"],
            "prefix_cutoff_basis": policy["prefix_cutoffs"]["basis"],
            "full_snapshot_fact_counts": state["full_snapshot_fact_counts"],
            "prefix_runs": state["prefix_runs"],
            "resource_limits": policy["resource_limits"],
            "outcomes_accessed": False,
            "runtime_changed": False,
            "order_authority": False,
        }

    return run_write_once_preflight(
        output_path=output_path,
        contract=contract,
        registration_order=order,
        record_loader=record_loader,
        prefix_loader=prefix_loader,
        synthetic=synthetic,
        readiness_attestation=readiness_attestation,
        additional_input_hashes={
            "locked_runner": _sha256(Path(__file__)),
            "runner_policy": _sha256(POLICY_PATH),
            "frozen_cohort_manifest": contract["source_pins"]["cohort"]["sha256"],
        },
        report_metadata_loader=report_metadata,
    )
