"""Adapter and prefix harness for the derivative-crowding blind preflight.

This module owns no database connection.  A future sidecar loader is invoked
only after the frozen readiness attestation passes.  The adapter consumes
causally assembled lifecycle observations and emits outcome-free terminal rows.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Sequence

from adapters.derivatives_sidecar_snapshot import (
    DerivativesSidecarSnapshot,
    load_cutoff_snapshot,
)
from features.derivative_crowding import (
    CrowdingEpisodeLifecycleObservation,
    CrowdingEpisodeLifecycleStatus,
)
from features.derivative_crowding_cohort import CohortCrowdingOrchestration
from scripts.run_derivative_crowding_blind_preflight import (
    assert_real_run_readiness,
    evaluate,
)
from scripts.validate_derivative_crowding_blind_preflight import (
    CONTRACT_PATH,
    validate as validate_contract,
)


_TERMINAL_PREFIX_LENGTH = {
    CrowdingEpisodeLifecycleStatus.FUNDING_EPISODE_EXPIRED_OR_RESET: 2,
    CrowdingEpisodeLifecycleStatus.FIRST_TRADE_THROUGH_NOT_RECLAIMED: 3,
    CrowdingEpisodeLifecycleStatus.MSS_EXPIRED: 4,
    CrowdingEpisodeLifecycleStatus.PARTICIPATION_NOT_CONFIRMED: 5,
    CrowdingEpisodeLifecycleStatus.NO_ELIGIBLE_FVG: 6,
    CrowdingEpisodeLifecycleStatus.CLOSE_BEYOND_RAID_EXTREME: 7,
    CrowdingEpisodeLifecycleStatus.FVG_FULLY_MITIGATED: 7,
    CrowdingEpisodeLifecycleStatus.FIRST_TOUCH_NO_REJECTION: 7,
    CrowdingEpisodeLifecycleStatus.ENTRY_EXPIRED_OR_MISSING_CONTIGUOUS_BAR: 8,
    CrowdingEpisodeLifecycleStatus.NO_CAUSAL_DESTINATION: 9,
    CrowdingEpisodeLifecycleStatus.INSUFFICIENT_NET_ROOM: 9,
    CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN: 10,
}


@dataclass(frozen=True, slots=True)
class BlindRecordBatch:
    records: tuple[dict[str, Any], ...]
    input_cutoff: str
    database_sha256: str
    registration_order: tuple[str, ...] = ()
    terminal_episode_keys: tuple[str, ...] = ()
    active_episode_keys: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        record_keys = tuple(str(item.get("episode_key", "")) for item in self.records)
        if len(record_keys) != len(set(record_keys)) or any(not key for key in record_keys):
            raise ValueError("blind batch records require unique episode keys")
        terminal_keys = self.terminal_episode_keys
        active_keys = self.active_episode_keys
        if terminal_keys:
            if len(terminal_keys) != len(set(terminal_keys)):
                raise ValueError("terminal episode keys must be unique")
            if set(record_keys) != set(terminal_keys):
                raise ValueError("terminal records do not reconcile with terminal lifecycles")
        if len(active_keys) != len(set(active_keys)):
            raise ValueError("active episode keys must be unique")
        if set(terminal_keys) & set(active_keys):
            raise ValueError("an episode cannot be both terminal and active")
        if self.registration_order:
            if len(self.registration_order) != len(set(self.registration_order)):
                raise ValueError("batch registration order must be unique")
            if any(item["symbol"] not in self.registration_order for item in self.records):
                raise ValueError("blind record symbol is outside batch registration order")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _iso(value: datetime) -> str:
    if value.utcoffset() is None:
        raise ValueError("lifecycle timestamps must be timezone-aware")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.utcoffset() is None:
        raise ValueError("identity cutoff must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _data_failure_prefix_length(item: CrowdingEpisodeLifecycleObservation) -> int:
    """Attribute a fail-closed data terminal to its furthest causal component."""
    if item.payoff is not None or item.target is not None or item.stop is not None:
        return 9
    if item.entry is not None:
        return 8
    if item.rejection is not None:
        return 7
    if item.fvg is not None:
        return 6
    if item.participation or item.mss is not None:
        return 5 if item.participation else 4
    if item.raid is not None:
        return 3
    if item.oi_buildup.qualifies:
        return 2
    return 1


def lifecycle_to_terminal_record(
    item: CrowdingEpisodeLifecycleObservation,
    contract: dict[str, Any],
) -> dict[str, Any]:
    """Convert one terminal lifecycle without inspecting any price outcome."""
    if not item.terminal or item.terminal_at is None:
        raise ValueError("blind preflight accepts terminal lifecycle observations only")
    if item.observation_only is not True or item.funding_or_path_outcome_read is not False:
        raise ValueError("lifecycle observation crossed the outcome-blind boundary")
    if item.reference_plan_count not in (0, 1):
        raise ValueError("one lifecycle may emit at most one reference plan")
    if item.status is CrowdingEpisodeLifecycleStatus.ACTIVE:
        raise ValueError("ACTIVE is not a terminal status")

    prefix_length = (
        _data_failure_prefix_length(item)
        if item.status
        is CrowdingEpisodeLifecycleStatus.REQUIRED_DATA_UNAVAILABLE_OR_CORRUPT
        else _TERMINAL_PREFIX_LENGTH[item.status]
    )
    stages = contract["funnel"]["stages"]
    net_rr = {1: None, 2: None, 3: None}
    if item.status is CrowdingEpisodeLifecycleStatus.ELIGIBLE_REFERENCE_PLAN:
        if item.cost_stress is None:
            raise ValueError("eligible lifecycle requires cost-stress evidence")
        for point in item.cost_stress.points:
            if point.multiplier not in net_rr or net_rr[point.multiplier] is not None:
                raise ValueError("cost-stress points must contain unique 1x/2x/3x rows")
            net_rr[point.multiplier] = float(point.net_rr)
        if any(value is None for value in net_rr.values()):
            raise ValueError("cost-stress evidence must contain 1x/2x/3x rows")

    return {
        "episode_key": item.episode_key,
        "symbol": item.symbol,
        "episode_started_at": _iso(item.episode_started_at),
        "terminal_at": _iso(item.terminal_at),
        "status": item.status.value,
        "reason_code": item.reason_code,
        "reached_stages": stages[:prefix_length],
        "reference_plan_count": item.reference_plan_count,
        "net_rr_1x": net_rr[1],
        "net_rr_2x": net_rr[2],
        "net_rr_3x": net_rr[3],
        "observation_only": True,
        "outcomes_accessed": False,
    }


def adapt_terminal_lifecycles(
    observations: Sequence[CrowdingEpisodeLifecycleObservation],
    contract: dict[str, Any],
) -> list[dict[str, Any]]:
    return [lifecycle_to_terminal_record(item, contract) for item in observations]


def cohort_orchestration_to_blind_batch(
    orchestration: CohortCrowdingOrchestration,
    contract: dict[str, Any],
    *,
    database_sha256: str,
) -> BlindRecordBatch:
    """Adapt terminal facts atomically while retaining ACTIVE reconciliation."""
    if orchestration.observation_only is not True:
        raise ValueError("cohort orchestration must remain observation-only")
    terminal = tuple(orchestration.terminal_lifecycles)
    active = tuple(orchestration.active_lifecycles)
    records = tuple(adapt_terminal_lifecycles(terminal, contract))
    return BlindRecordBatch(
        records=records,
        input_cutoff=orchestration.cutoff_at.isoformat(),
        database_sha256=database_sha256,
        registration_order=orchestration.registration_order,
        terminal_episode_keys=tuple(item.episode_key for item in terminal),
        active_episode_keys=tuple(item.episode_key for item in active),
    )


def make_sidecar_record_loader(
    *,
    database_path: str | Path,
    cutoff_at: datetime,
    cohort: tuple[str, ...],
    contract: dict[str, Any],
    annotator: Callable[
        [DerivativesSidecarSnapshot],
        Sequence[CrowdingEpisodeLifecycleObservation],
    ],
) -> Callable[[], BlindRecordBatch]:
    """Build the loader invoked only after the write-once readiness lock."""

    def load() -> BlindRecordBatch:
        snapshot = load_cutoff_snapshot(
            database_path,
            cutoff_at=cutoff_at,
            cohort=cohort,
        )
        records = adapt_terminal_lifecycles(annotator(snapshot), contract)
        return BlindRecordBatch(
            records=tuple(records),
            input_cutoff=snapshot.cutoff_at.isoformat(),
            database_sha256=snapshot.database_sha256,
        )

    return load


def _signature(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row["episode_key"],
        row["terminal_at"],
        row["status"],
        row["reason_code"],
        tuple(row["reached_stages"]),
        row["reference_plan_count"],
        row["net_rr_1x"],
        row["net_rr_2x"],
        row["net_rr_3x"],
    )


def audit_prefix_invariance(
    full_records: Sequence[dict[str, Any]],
    prefix_runs: Sequence[dict[str, Any]],
    contract: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compare six independently recomputed prefixes with the full future suffix."""
    expected_pairs = {
        (symbol, float(fraction))
        for symbol in contract["prefix_audit"]["symbols"]
        for fraction in contract["prefix_audit"]["cutoff_fractions"]
    }
    observed_pairs = {(run["symbol"], float(run["fraction"])) for run in prefix_runs}
    if observed_pairs != expected_pairs or len(prefix_runs) != len(expected_pairs):
        raise ValueError("prefix runs must cover the six frozen symbol/fraction pairs exactly")

    results = []
    for run in sorted(prefix_runs, key=lambda value: (value["symbol"], float(value["fraction"]))):
        symbol = run["symbol"]
        cutoff = datetime.fromisoformat(run["cutoff"].replace("Z", "+00:00"))
        if cutoff.utcoffset() is None:
            raise ValueError("prefix cutoff must be timezone-aware")
        expected = sorted(
            _signature(row)
            for row in full_records
            if row["symbol"] == symbol
            and datetime.fromisoformat(row["terminal_at"].replace("Z", "+00:00"))
            <= cutoff
        )
        actual = sorted(_signature(row) for row in run["records"])
        results.append(
            {
                "symbol": symbol,
                "fraction": float(run["fraction"]),
                "cutoff": _iso(cutoff),
                "exact_match": actual == expected,
                "comparable_terminal_records": len(expected),
            }
        )
    return results


def run_write_once_preflight(
    *,
    output_path: Path,
    contract: dict[str, Any],
    registration_order: Sequence[str],
    record_loader: Callable[[], Sequence[dict[str, Any]] | BlindRecordBatch],
    prefix_loader: Callable[[Sequence[dict[str, Any]]], Sequence[dict[str, Any]]],
    synthetic: bool = False,
    readiness_attestation: dict[str, Any] | None = None,
    additional_input_hashes: dict[str, str] | None = None,
    report_metadata_loader: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Run one preflight, with readiness checked before invoking either loader."""
    if output_path.exists():
        raise FileExistsError(f"blind preflight report is write-once: {output_path}")
    canonical_contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    if contract != canonical_contract or not all(validate_contract(contract).values()):
        raise ValueError("preflight requires the canonical valid frozen contract")
    if synthetic:
        if readiness_attestation is not None:
            raise ValueError("synthetic runs do not accept real readiness attestations")
    else:
        if readiness_attestation is None:
            raise PermissionError("real blind annotation requires a readiness attestation")
        assert_real_run_readiness(readiness_attestation, contract)

    loaded = record_loader()
    if isinstance(loaded, BlindRecordBatch):
        records = list(loaded.records)
        loaded_identity = {
            "input_cutoff": loaded.input_cutoff,
            "database_sha256": loaded.database_sha256,
        }
        has_lifecycle_reconciliation = bool(
            loaded.registration_order
            or loaded.terminal_episode_keys
            or loaded.active_episode_keys
        )
        lifecycle_reconciliation = (
            {
                "registration_order": list(loaded.registration_order),
                "terminal_episode_count": len(loaded.terminal_episode_keys),
                "active_episode_count": len(loaded.active_episode_keys),
                "lifecycle_episode_count": (
                    len(loaded.terminal_episode_keys)
                    + len(loaded.active_episode_keys)
                ),
                "terminal_records_reconciled": (
                    len(records) == len(loaded.terminal_episode_keys)
                ),
            }
            if has_lifecycle_reconciliation
            else None
        )
    else:
        records = list(loaded)
        loaded_identity = None
        lifecycle_reconciliation = None
    if not synthetic:
        if loaded_identity is None:
            raise ValueError("real loader must return a hash-bound BlindRecordBatch")
        if (
            _time(loaded_identity["input_cutoff"])
            != _time(readiness_attestation["input_cutoff"])
            or loaded_identity["database_sha256"]
            != readiness_attestation["database_sha256"]
        ):
            raise ValueError(
                "loaded sidecar identity conflicts with readiness attestation"
            )
    prefix_runs = list(prefix_loader(records))
    prefix_checks = audit_prefix_invariance(records, prefix_runs, contract)
    report = evaluate(records, contract, registration_order, prefix_checks)
    report["run_mode"] = "SYNTHETIC_VALIDATION" if synthetic else "REAL_WRITE_ONCE"
    report["readiness_identity"] = (
        None
        if synthetic
        else loaded_identity
    )
    report["lifecycle_reconciliation"] = lifecycle_reconciliation
    evaluator_path = Path(__file__).with_name(
        "run_derivative_crowding_blind_preflight.py"
    )
    source_root = Path(__file__).resolve().parents[1] / "src" / "features"
    report["input_hashes"] = {
        "contract": _sha256(CONTRACT_PATH),
        "adapter": _sha256(Path(__file__)),
        "evaluator": _sha256(evaluator_path),
        "one_symbol_orchestration": _sha256(
            source_root / "derivative_crowding_orchestrator.py"
        ),
        "cohort_orchestration": _sha256(
            source_root / "derivative_crowding_cohort.py"
        ),
        "lifecycle_implementation": contract["source_pins"][
            "lifecycle_implementation"
        ]["sha256"],
    }
    if additional_input_hashes:
        overlap = set(report["input_hashes"]) & set(additional_input_hashes)
        if overlap:
            raise ValueError(f"additional input hashes overwrite reserved keys: {sorted(overlap)}")
        if any(
            not isinstance(value, str)
            or len(value) != 64
            or any(character not in "0123456789abcdef" for character in value.lower())
            for value in additional_input_hashes.values()
        ):
            raise ValueError("additional input hashes must be SHA-256 hex digests")
        report["input_hashes"].update(additional_input_hashes)
    if report_metadata_loader is not None:
        report["runner_evidence"] = report_metadata_loader()
    with output_path.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return report
