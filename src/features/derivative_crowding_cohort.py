"""Atomic cohort orchestration for cutoff-bound derivative-crowding facts."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol, Sequence

from features.derivative_crowding import CrowdingEpisodeLifecycleObservation
from features.derivative_crowding_orchestrator import (
    DerivativesSnapshot,
    OneSymbolCrowdingOrchestration,
    orchestrate_one_symbol_crowding_snapshot,
)


class SymbolProjection(Protocol):
    def __call__(
        self,
        snapshot: DerivativesSnapshot,
        *,
        symbol: str,
    ) -> OneSymbolCrowdingOrchestration: ...


@dataclass(frozen=True, slots=True)
class CohortCrowdingOrchestration:
    """Complete, ordered cohort result with explicit right-censoring."""

    cutoff_at: datetime
    registration_order: tuple[str, ...]
    symbol_results: tuple[OneSymbolCrowdingOrchestration, ...]
    terminal_lifecycles: tuple[CrowdingEpisodeLifecycleObservation, ...]
    active_lifecycles: tuple[CrowdingEpisodeLifecycleObservation, ...]
    observation_only: bool = True

    @property
    def lifecycle_count(self) -> int:
        return len(self.terminal_lifecycles) + len(self.active_lifecycles)


def _utc(value: datetime, name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware")
    return value.astimezone(timezone.utc)


def _validate_registration_order(
    snapshot: DerivativesSnapshot,
    registration_order: Sequence[str],
) -> tuple[str, ...]:
    order = tuple(registration_order)
    if not order:
        raise ValueError("registration_order must not be empty")
    if len(order) != len(set(order)):
        raise ValueError("registration_order must contain unique symbols")
    if any(not symbol or symbol != symbol.upper() for symbol in order):
        raise ValueError("registration_order symbols must be non-empty uppercase values")
    cohort = tuple(snapshot.cohort)
    if len(cohort) != len(set(cohort)):
        raise ValueError("snapshot cohort must contain unique symbols")
    if set(order) != set(cohort) or len(order) != len(cohort):
        raise ValueError("registration_order must exactly match snapshot cohort membership")
    return order


def orchestrate_crowding_cohort(
    snapshot: DerivativesSnapshot,
    *,
    registration_order: Sequence[str],
    projector: SymbolProjection = orchestrate_one_symbol_crowding_snapshot,
) -> CohortCrowdingOrchestration:
    """Project every registered symbol atomically in canonical order.

    Results remain local until every symbol and lifecycle identity reconciles;
    an exception therefore cannot expose a partial cohort result.
    """
    cutoff_at = _utc(snapshot.cutoff_at, "snapshot.cutoff_at")
    order = _validate_registration_order(snapshot, registration_order)
    results: list[OneSymbolCrowdingOrchestration] = []
    terminal: list[CrowdingEpisodeLifecycleObservation] = []
    active: list[CrowdingEpisodeLifecycleObservation] = []
    episode_keys: set[str] = set()

    for symbol in order:
        result = projector(snapshot, symbol=symbol)
        if result.symbol != symbol:
            raise ValueError("symbol projector returned a result for the wrong symbol")
        if _utc(result.cutoff_at, "symbol_result.cutoff_at") != cutoff_at:
            raise ValueError("symbol projector returned a conflicting cutoff")
        if result.observation_only is not True:
            raise ValueError("cohort projection must remain observation-only")
        lifecycles = tuple(result.lifecycles)
        if len(lifecycles) != len(result.terminal_lifecycles) + len(
            result.active_lifecycles
        ):
            raise ValueError("symbol lifecycle terminal/active reconciliation failed")
        if any(not item.terminal for item in result.terminal_lifecycles):
            raise ValueError("terminal lifecycle partition contains an active episode")
        if any(item.terminal for item in result.active_lifecycles):
            raise ValueError("active lifecycle partition contains a terminal episode")
        partition_keys = sorted(
            item.episode_key
            for item in (*result.terminal_lifecycles, *result.active_lifecycles)
        )
        if sorted(item.episode_key for item in lifecycles) != partition_keys:
            raise ValueError("symbol lifecycle partition rewrites observations")
        for lifecycle in lifecycles:
            if lifecycle.symbol != symbol:
                raise ValueError("lifecycle symbol conflicts with its projection")
            if _utc(lifecycle.episode_started_at, "lifecycle.episode_started_at") > cutoff_at:
                raise ValueError("future lifecycle start entered the cohort projection")
            if lifecycle.terminal and (
                lifecycle.terminal_at is None
                or _utc(lifecycle.terminal_at, "lifecycle.terminal_at") > cutoff_at
            ):
                raise ValueError("future or missing terminal time entered the cohort projection")
            if lifecycle.episode_key in episode_keys:
                raise ValueError("duplicate episode key across cohort projection")
            episode_keys.add(lifecycle.episode_key)
            if lifecycle.terminal:
                terminal.append(lifecycle)
            else:
                active.append(lifecycle)
        results.append(result)

    rank = {symbol: index for index, symbol in enumerate(order)}
    lifecycle_key = lambda item: (
        rank[item.symbol],
        item.episode_started_at,
        item.episode_key,
    )
    return CohortCrowdingOrchestration(
        cutoff_at=cutoff_at,
        registration_order=order,
        symbol_results=tuple(results),
        terminal_lifecycles=tuple(sorted(terminal, key=lifecycle_key)),
        active_lifecycles=tuple(sorted(active, key=lifecycle_key)),
    )
