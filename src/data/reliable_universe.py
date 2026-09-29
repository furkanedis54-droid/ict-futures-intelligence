"""Pure point-in-time census for the prospective reliable-altcoin universe."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
from statistics import median
from typing import Any, Iterable, Mapping, Sequence
from math import ceil


@dataclass(frozen=True, slots=True)
class ReliableUniversePolicy:
    policy_version: str
    minimum_listing_age_days: int
    provisional_minimum_24h_quote_volume_usdt: Decimal
    stable_base_assets: frozenset[str]
    required_daily_snapshots: int
    minimum_passing_snapshots: int
    minimum_median_24h_quote_volume_usdt: Decimal
    minimum_daily_24h_quote_volume_usdt: Decimal
    minimum_h1_completeness: float
    minimum_capture_rate: float
    maximum_median_spread_bps: float
    maximum_p90_spread_bps: float
    depth_notional_usdt: Decimal
    maximum_p90_depth_slippage_bps: float
    minimum_epoch_days: int


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    return value.astimezone(timezone.utc)


def _decimal(value: object, *, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be decimal-compatible") from exc
    if not result.is_finite() or result < 0:
        raise ValueError(f"{field} must be finite and non-negative")
    return result


def load_reliable_universe_policy(path: Path) -> ReliableUniversePolicy:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1:
        raise ValueError("unsupported reliable-altcoin policy schema")
    if payload.get("policy_version") != "reliable-altcoin-discovery-v1":
        raise ValueError("unsupported reliable-altcoin policy version")
    if payload.get("status") != "ACTIVE_OBSERVATION_ONLY":
        raise ValueError("reliable-altcoin discovery must be observation-only")
    if payload.get("scope") != "ALL_TRADING_USDT_PERPETUALS":
        raise ValueError("reliable-altcoin scope is unsafe")
    closed_flags = (
        "changes_core_100_membership",
        "changes_strategy_decisions",
        "changes_portfolio_decisions",
        "changes_forward_gates",
        "real_order_submission",
    )
    if any(payload.get(name) is not False for name in closed_flags):
        raise ValueError("reliable-altcoin policy gained forbidden authority")
    minimum_age = int(payload["minimum_listing_age_days"])
    if minimum_age <= 0:
        raise ValueError("minimum listing age must be positive")
    stable_assets = payload.get("stable_base_assets")
    if not isinstance(stable_assets, list) or not stable_assets:
        raise ValueError("stable_base_assets must be a non-empty list")
    stable = frozenset(str(item).strip().upper() for item in stable_assets)
    if "" in stable:
        raise ValueError("stable_base_assets must not contain empty values")

    longitudinal = payload.get("longitudinal_admission")
    epoch = payload.get("cohort_epoch")
    if not isinstance(longitudinal, dict) or not isinstance(epoch, dict):
        raise ValueError("longitudinal admission and cohort epoch are required")
    required = int(longitudinal.get("required_daily_snapshots", 0))
    passing = int(longitudinal.get("minimum_passing_snapshots", 0))
    if required <= 0 or not 0 < passing <= required:
        raise ValueError("invalid longitudinal snapshot gate")
    minimum_h1 = float(longitudinal.get("minimum_h1_completeness", 0.0))
    capture_fields = (
        "minimum_quote_capture_rate",
        "minimum_l1_capture_rate",
        "minimum_depth_capture_rate",
    )
    captures = tuple(float(longitudinal.get(name, 0.0)) for name in capture_fields)
    if not 0.0 < minimum_h1 <= 1.0 or any(not 0.0 < item <= 1.0 for item in captures):
        raise ValueError("continuity and capture rates must be in (0, 1]")
    if len(set(captures)) != 1:
        raise ValueError("quote, L1, and depth capture gates must match in V1")
    median_spread = float(longitudinal.get("maximum_median_spread_bps", 0.0))
    p90_spread = float(longitudinal.get("maximum_p90_spread_bps", 0.0))
    p90_slippage = float(
        longitudinal.get("maximum_p90_depth_slippage_bps", 0.0)
    )
    if not 0 < median_spread <= p90_spread or p90_slippage <= 0:
        raise ValueError("spread and depth-slippage gates must be positive")
    if epoch.get("membership_is_fixed_within_epoch") is not True:
        raise ValueError("discovery membership must be fixed within an epoch")
    if epoch.get("new_members_are_prospective_only") is not True:
        raise ValueError("new discovery members must be prospective only")
    if epoch.get("recovered_history_counts_as_live") is not False:
        raise ValueError("recovered history must not count as live")
    epoch_days = int(epoch.get("minimum_epoch_days", 0))
    if epoch_days <= 0:
        raise ValueError("minimum epoch days must be positive")

    return ReliableUniversePolicy(
        policy_version=str(payload["policy_version"]),
        minimum_listing_age_days=minimum_age,
        provisional_minimum_24h_quote_volume_usdt=_decimal(
            payload["provisional_minimum_24h_quote_volume_usdt"],
            field="provisional_minimum_24h_quote_volume_usdt",
        ),
        stable_base_assets=stable,
        required_daily_snapshots=required,
        minimum_passing_snapshots=passing,
        minimum_median_24h_quote_volume_usdt=_decimal(
            longitudinal.get("minimum_median_24h_quote_volume_usdt"),
            field="minimum_median_24h_quote_volume_usdt",
        ),
        minimum_daily_24h_quote_volume_usdt=_decimal(
            longitudinal.get("minimum_daily_24h_quote_volume_usdt"),
            field="minimum_daily_24h_quote_volume_usdt",
        ),
        minimum_h1_completeness=minimum_h1,
        minimum_capture_rate=captures[0],
        maximum_median_spread_bps=median_spread,
        maximum_p90_spread_bps=p90_spread,
        depth_notional_usdt=_decimal(
            longitudinal.get("depth_notional_usdt"), field="depth_notional_usdt"
        ),
        maximum_p90_depth_slippage_bps=p90_slippage,
        minimum_epoch_days=epoch_days,
    )


def build_reliable_universe_census(
    *,
    exchange_info: Mapping[str, Any],
    tickers: Sequence[Mapping[str, Any]],
    observed_at: datetime,
    core_symbols: Iterable[str],
    policy: ReliableUniversePolicy,
) -> dict[str, Any]:
    """Classify all current contracts without claiming longitudinal reliability."""
    now = _utc(observed_at)
    contracts = exchange_info.get("symbols")
    if not isinstance(contracts, list):
        raise ValueError("exchange_info.symbols must be a list")
    ticker_by_symbol: dict[str, Decimal] = {}
    for item in tickers:
        symbol = str(item.get("symbol", "")).strip().upper()
        if not symbol or symbol in ticker_by_symbol:
            raise ValueError("ticker symbols must be non-empty and unique")
        ticker_by_symbol[symbol] = _decimal(
            item.get("quoteVolume", "0"), field=f"{symbol}.quoteVolume"
        )

    core = tuple(str(item).strip().upper() for item in core_symbols)
    if not core or any(not symbol for symbol in core) or len(set(core)) != len(core):
        raise ValueError("core_symbols must be non-empty and unique")
    core_set = set(core)
    cutoff = now - timedelta(days=policy.minimum_listing_age_days)
    rows: list[dict[str, Any]] = []
    excluded_reasons: dict[str, int] = {}

    seen_contracts: set[str] = set()
    for raw in contracts:
        symbol = str(raw.get("symbol", "")).strip().upper()
        if not symbol or symbol in seen_contracts:
            raise ValueError("exchange contract symbols must be non-empty and unique")
        seen_contracts.add(symbol)
        base = str(raw.get("baseAsset", "")).strip().upper()
        reason = None
        if raw.get("status") != "TRADING":
            reason = "NOT_TRADING"
        elif raw.get("quoteAsset") != "USDT":
            reason = "NOT_USDT_QUOTED"
        elif raw.get("contractType") != "PERPETUAL":
            reason = "NOT_PERPETUAL"
        elif base in policy.stable_base_assets:
            reason = "STABLE_BASE_ASSET"
        if reason is not None:
            excluded_reasons[reason] = excluded_reasons.get(reason, 0) + 1
            continue
        if not symbol or symbol not in ticker_by_symbol:
            raise ValueError(f"active contract lacks ticker evidence: {symbol!r}")
        try:
            onboard_ms = int(raw.get("onboardDate", 0))
            onboard_at = datetime.fromtimestamp(onboard_ms / 1000, tz=timezone.utc)
        except (OSError, OverflowError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid onboardDate for {symbol}") from exc
        age_days = max(0, (now - onboard_at).days)
        volume = ticker_by_symbol[symbol]
        blockers: list[str] = []
        if onboard_at > cutoff:
            blockers.append("LISTING_AGE_INCOMPLETE")
        if volume < policy.provisional_minimum_24h_quote_volume_usdt:
            blockers.append("CURRENT_QUOTE_VOLUME_BELOW_PROVISIONAL_FLOOR")
        bucket = (
            "CORE_100_FIXED"
            if symbol in core_set
            else "PROVISIONAL_EXTENSION"
            if not blockers
            else "OBSERVE_ONLY"
        )
        rows.append({
            "symbol": symbol,
            "base_asset": base,
            "onboard_at": onboard_at.isoformat(),
            "listing_age_days": age_days,
            "quote_volume_24h_usdt": format(volume, "f"),
            "bucket": bucket,
            "provisional_blockers": blockers,
            "longitudinal_reliability_confirmed": False,
        })

    rows.sort(key=lambda item: (-Decimal(item["quote_volume_24h_usdt"]), item["symbol"]))
    observed_symbols = {row["symbol"] for row in rows}
    missing_core = sorted(core_set.difference(observed_symbols))
    counts = {
        name: sum(row["bucket"] == name for row in rows)
        for name in ("CORE_100_FIXED", "PROVISIONAL_EXTENSION", "OBSERVE_ONLY")
    }
    return {
        "schema_version": 1,
        "policy_version": policy.policy_version,
        "mode": "POINT_IN_TIME_DISCOVERY_CENSUS",
        "observed_at": now.isoformat(),
        "venue": "BINANCE_USD_M_FUTURES",
        "counts": {
            "active_non_stable_usdt_perpetuals": len(rows),
            **counts,
            "missing_core_symbols": len(missing_core),
        },
        "missing_core_symbols": missing_core,
        "excluded_contract_reasons": dict(sorted(excluded_reasons.items())),
        "symbols": rows,
        "authority": {
            "changes_core_100_membership": False,
            "changes_strategy_decisions": False,
            "changes_forward_gates": False,
            "real_order_submission": False,
        },
        "limitation": (
            "PROVISIONAL_EXTENSION is a one-snapshot discovery label, not a "
            "reliability or edge claim; longitudinal admission remains required."
        ),
    }


def project_discovery_capacity(
    census: Mapping[str, Any],
    *,
    request_weight_capacity: int,
    proven_stream_shard_size: int = 100,
) -> dict[str, Any]:
    """Project conservative startup/sharding needs without deploying a collector."""
    if request_weight_capacity <= 0 or proven_stream_shard_size <= 0:
        raise ValueError("capacity and shard size must be positive")
    counts = census.get("counts")
    if not isinstance(counts, Mapping):
        raise ValueError("census counts are required")
    core = int(counts.get("CORE_100_FIXED", 0))
    extension = int(counts.get("PROVISIONAL_EXTENSION", 0))
    total = core + extension
    if total <= 0:
        raise ValueError("capacity population must be positive")
    # Current warm-up makes one recent-history request and normally one bridge
    # request per symbol. LIMIT 101 and a <=499 bridge each cost weight 2. A
    # maximum-size bridge page costs weight 10, so both cases remain visible.
    nominal_weight = total * 4
    conservative_weight = total * 12
    return {
        "schema_version": 1,
        "mode": "NO_DEPLOYMENT_CAPACITY_PROJECTION",
        "population": {
            "core_active": core,
            "provisional_extension": extension,
            "projected_total": total,
        },
        "streaming": {
            "proven_max_symbols_per_shard": proven_stream_shard_size,
            "minimum_shards": ceil(total / proven_stream_shard_size),
            "single_combined_stream_authorized": False,
        },
        "startup_public_get": {
            "nominal_request_count": total * 2,
            "nominal_request_weight": nominal_weight,
            "conservative_request_weight": conservative_weight,
            "budget_capacity_per_minute": request_weight_capacity,
            "minimum_nominal_budget_windows": ceil(
                nominal_weight / request_weight_capacity
            ),
            "minimum_conservative_budget_windows": ceil(
                conservative_weight / request_weight_capacity
            ),
            "parallel_burst_authorized": False,
        },
        "authority": {
            "deploy_collector": False,
            "change_strategy": False,
            "change_forward_gates": False,
            "real_order_submission": False,
        },
    }


def plan_provisional_extension_shards(
    census: Mapping[str, Any], *, maximum_symbols_per_shard: int = 100
) -> dict[str, Any]:
    """Freeze deterministic provisional-only shards without deploying them."""
    if maximum_symbols_per_shard <= 0:
        raise ValueError("maximum_symbols_per_shard must be positive")
    rows = census.get("symbols")
    if not isinstance(rows, list):
        raise ValueError("census symbols are required")
    provisional: list[str] = []
    core: set[str] = set()
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("census symbol rows must be objects")
        symbol = str(row.get("symbol", "")).strip().upper()
        if not symbol or symbol in seen:
            raise ValueError("census symbols must be non-empty and unique")
        seen.add(symbol)
        bucket = row.get("bucket")
        if bucket == "CORE_100_FIXED":
            core.add(symbol)
        elif bucket == "PROVISIONAL_EXTENSION":
            provisional.append(symbol)
        elif bucket != "OBSERVE_ONLY":
            raise ValueError(f"unsupported census bucket: {bucket!r}")
    if core.intersection(provisional):
        raise ValueError("provisional shards must not contain core symbols")
    shards = [
        {
            "shard_id": f"RELIABLE-ALT-DISCOVERY-{index + 1:02d}",
            "symbols": provisional[start:start + maximum_symbols_per_shard],
        }
        for index, start in enumerate(
            range(0, len(provisional), maximum_symbols_per_shard)
        )
    ]
    return {
        "schema_version": 1,
        "policy_version": census.get("policy_version"),
        "census_observed_at": census.get("observed_at"),
        "mode": "PROVISIONAL_SHARD_PLAN_NOT_DEPLOYED",
        "maximum_symbols_per_shard": maximum_symbols_per_shard,
        "provisional_symbol_count": len(provisional),
        "shard_count": len(shards),
        "shards": shards,
        "authority": {
            "deploy_collector": False,
            "change_core_membership": False,
            "change_strategy": False,
            "real_order_submission": False,
        },
    }


def evaluate_longitudinal_admission(
    snapshots: Sequence[Mapping[str, Any]],
    *,
    policy: ReliableUniversePolicy,
    execution_quality: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate the latest distinct UTC-day window without filling missing days."""
    by_day: dict[str, Mapping[str, Any]] = {}
    for snapshot in snapshots:
        if snapshot.get("schema_version") != 1:
            raise ValueError("unsupported census snapshot schema")
        if snapshot.get("policy_version") != policy.policy_version:
            raise ValueError("census snapshot policy mismatch")
        if snapshot.get("mode") != "POINT_IN_TIME_DISCOVERY_CENSUS":
            raise ValueError("unexpected census snapshot mode")
        observed_at = datetime.fromisoformat(str(snapshot["observed_at"]))
        day = _utc(observed_at).date().isoformat()
        if day in by_day:
            raise ValueError("only one immutable census snapshot per UTC day is allowed")
        by_day[day] = snapshot
    ordered_days = sorted(by_day)
    window_days = ordered_days[-policy.required_daily_snapshots:]
    window = [by_day[day] for day in window_days]
    window_complete = len(window) == policy.required_daily_snapshots
    remaining_window_days = max(0, policy.required_daily_snapshots - len(window))
    calendar_days: list[str] = []
    if window_days:
        day_cursor = datetime.fromisoformat(window_days[0]).date()
        last_day = datetime.fromisoformat(window_days[-1]).date()
        while day_cursor <= last_day:
            calendar_days.append(day_cursor.isoformat())
            day_cursor += timedelta(days=1)
    missing_calendar_days = sorted(set(calendar_days) - set(window_days))
    consecutive_suffix_days = 0
    if window_days:
        observed_day_set = set(window_days)
        suffix_cursor = datetime.fromisoformat(window_days[-1]).date()
        while suffix_cursor.isoformat() in observed_day_set:
            consecutive_suffix_days += 1
            suffix_cursor -= timedelta(days=1)

    core: set[str] = set()
    observations: dict[str, list[Mapping[str, Any]]] = {}
    non_core_by_day: dict[str, dict[str, str]] = {}
    for day, snapshot in zip(window_days, window, strict=True):
        rows = snapshot.get("symbols")
        if not isinstance(rows, list):
            raise ValueError("census snapshot symbols must be a list")
        seen: set[str] = set()
        daily_non_core: dict[str, str] = {}
        for row in rows:
            if not isinstance(row, Mapping):
                raise ValueError("census snapshot symbol rows must be objects")
            symbol = str(row.get("symbol", "")).strip().upper()
            if not symbol or symbol in seen:
                raise ValueError("daily census symbols must be non-empty and unique")
            seen.add(symbol)
            bucket = row.get("bucket")
            if bucket == "CORE_100_FIXED":
                core.add(symbol)
            elif bucket in {"PROVISIONAL_EXTENSION", "OBSERVE_ONLY"}:
                observations.setdefault(symbol, []).append(row)
                daily_non_core[symbol] = str(bucket)
            else:
                raise ValueError(f"unsupported census bucket: {bucket!r}")
        non_core_by_day[day] = daily_non_core

    daily_populations = [
        {
            "utc_day": day,
            "non_core_symbol_count": len(non_core_by_day[day]),
            "provisional_extension_count": sum(
                bucket == "PROVISIONAL_EXTENSION"
                for bucket in non_core_by_day[day].values()
            ),
            "observe_only_count": sum(
                bucket == "OBSERVE_ONLY"
                for bucket in non_core_by_day[day].values()
            ),
        }
        for day in window_days
    ]
    transitions = []
    for previous_day, current_day in zip(window_days, window_days[1:]):
        previous = non_core_by_day[previous_day]
        current = non_core_by_day[current_day]
        shared = set(previous) & set(current)
        transitions.append({
            "from_utc_day": previous_day,
            "to_utc_day": current_day,
            "appeared_symbols": sorted(set(current) - set(previous)),
            "disappeared_symbols": sorted(set(previous) - set(current)),
            "bucket_changes": [
                {
                    "symbol": symbol,
                    "from_bucket": previous[symbol],
                    "to_bucket": current[symbol],
                }
                for symbol in sorted(shared)
                if previous[symbol] != current[symbol]
            ],
        })

    quality = execution_quality or {}
    results = []
    for symbol in sorted(observations):
        rows = observations[symbol]
        volumes = [
            _decimal(row.get("quote_volume_24h_usdt"), field=f"{symbol}.volume")
            for row in rows
        ]
        passing = sum(
            int(row.get("listing_age_days", -1)) >= policy.minimum_listing_age_days
            and volume >= policy.minimum_daily_24h_quote_volume_usdt
            for row, volume in zip(rows, volumes, strict=True)
        )
        median_volume = median(volumes) if volumes else Decimal("0")
        liquidity_ready = (
            window_complete
            and passing >= policy.minimum_passing_snapshots
            and median_volume >= policy.minimum_median_24h_quote_volume_usdt
        )
        reasons: list[str] = []
        execution_ready = False
        metrics = quality.get(symbol)
        if not window_complete:
            reasons.append("LONGITUDINAL_WINDOW_INCOMPLETE")
        elif passing < policy.minimum_passing_snapshots:
            reasons.append("LIQUIDITY_PASS_DAYS_INSUFFICIENT")
        elif median_volume < policy.minimum_median_24h_quote_volume_usdt:
            reasons.append("MEDIAN_QUOTE_VOLUME_INSUFFICIENT")
        elif not isinstance(metrics, Mapping):
            reasons.append("EXECUTION_QUALITY_MISSING")
        else:
            metric_checks = (
                (int(metrics.get("observed_days", 0)) >= policy.required_daily_snapshots,
                 "EXECUTION_OBSERVATION_DAYS_INSUFFICIENT"),
                (float(metrics.get("h1_completeness", 0.0)) >= policy.minimum_h1_completeness,
                 "H1_COMPLETENESS_INSUFFICIENT"),
                (float(metrics.get("quote_capture_rate", 0.0)) >= policy.minimum_capture_rate,
                 "QUOTE_CAPTURE_INSUFFICIENT"),
                (float(metrics.get("l1_capture_rate", 0.0)) >= policy.minimum_capture_rate,
                 "L1_CAPTURE_INSUFFICIENT"),
                (float(metrics.get("depth_capture_rate", 0.0)) >= policy.minimum_capture_rate,
                 "DEPTH_CAPTURE_INSUFFICIENT"),
                (float(metrics.get("depth_full_fill_rate", 0.0)) >= policy.minimum_capture_rate,
                 "DEPTH_FULL_FILL_RATE_INSUFFICIENT"),
                (float(metrics.get("median_spread_bps", float("inf"))) <= policy.maximum_median_spread_bps,
                 "MEDIAN_SPREAD_EXCESSIVE"),
                (float(metrics.get("p90_spread_bps", float("inf"))) <= policy.maximum_p90_spread_bps,
                 "P90_SPREAD_EXCESSIVE"),
                (_decimal(metrics.get("depth_notional_usdt", "0"), field=f"{symbol}.depth_notional") == policy.depth_notional_usdt,
                 "DEPTH_NOTIONAL_MISMATCH"),
                (float(metrics.get("p90_depth_slippage_bps", float("inf"))) <= policy.maximum_p90_depth_slippage_bps,
                 "P90_DEPTH_SLIPPAGE_EXCESSIVE"),
            )
            reasons.extend(reason for passed, reason in metric_checks if not passed)
            execution_ready = not reasons
        results.append({
            "symbol": symbol,
            "observed_days": len(rows),
            "liquidity_passing_days": passing,
            "maximum_possible_liquidity_passing_days": passing + remaining_window_days,
            "liquidity_pass_day_gate_still_possible": (
                passing + remaining_window_days >= policy.minimum_passing_snapshots
            ),
            "median_24h_quote_volume_usdt": format(median_volume, "f"),
            "liquidity_ready": liquidity_ready,
            "execution_quality_ready": execution_ready,
            "admission_ready": liquidity_ready and execution_ready,
            "reason_codes": reasons,
        })

    ready = sum(item["admission_ready"] for item in results)
    liquidity_ready_count = sum(item["liquidity_ready"] for item in results)
    pending_execution = sum(
        item["liquidity_ready"] and not item["execution_quality_ready"]
        for item in results
    )
    pass_day_possible = sum(
        item["liquidity_pass_day_gate_still_possible"] for item in results
    )
    present_every_day = sum(
        len(rows) == len(window) for rows in observations.values()
    ) if window else 0
    if not window_complete:
        status = "COLLECTING_LONGITUDINAL_CENSUS"
    elif pending_execution:
        status = "EXECUTION_QUALITY_PENDING"
    elif ready:
        status = "READY_FOR_FIXED_EPOCH_REVIEW"
    else:
        status = "NO_ADMISSIBLE_EXTENSION"
    return {
        "schema_version": 1,
        "policy_version": policy.policy_version,
        "mode": "LONGITUDINAL_ADMISSION_REVIEW",
        "status": status,
        "window": {
            "required_distinct_utc_days": policy.required_daily_snapshots,
            "observed_distinct_utc_days": len(window),
            "days": window_days,
            "complete": window_complete,
            "missing_days_are_backfilled": False,
        },
        "calendar_coverage": {
            "status": "GAPS_DETECTED" if missing_calendar_days else "COMPLETE_TO_OBSERVED_SPAN",
            "first_observed_utc_day": window_days[0] if window_days else None,
            "last_observed_utc_day": window_days[-1] if window_days else None,
            "calendar_span_days": len(calendar_days),
            "observed_distinct_utc_days": len(window_days),
            "missing_utc_day_count": len(missing_calendar_days),
            "missing_utc_days": missing_calendar_days,
            "latest_consecutive_observed_days": consecutive_suffix_days,
            "missing_days_are_backfilled": False,
            "changes_admission_decisions": False,
            "real_order_submission": False,
        },
        "counts": {
            "non_core_symbols_observed": len(results),
            "liquidity_ready": liquidity_ready_count,
            "execution_quality_pending": pending_execution,
            "admission_ready": ready,
        },
        "liquidity_pass_day_projection": {
            "status": "FINAL" if window_complete else "PROVISIONAL",
            "required_passing_days": policy.minimum_passing_snapshots,
            "observed_window_days": len(window),
            "remaining_window_days": remaining_window_days,
            "current_window_gate_still_possible": pass_day_possible,
            "current_window_gate_mathematically_impossible": len(results) - pass_day_possible,
            "does_not_predict_median_volume_or_execution_quality": True,
            "changes_admission_decisions": False,
            "real_order_submission": False,
        },
        "universe_stability": {
            "status": (
                "NO_TRANSITION_YET"
                if len(window_days) < 2
                else "COMPLETE_WINDOW" if window_complete else "PROVISIONAL"
            ),
            "observed_window_days": len(window_days),
            "distinct_non_core_symbols": len(observations),
            "present_every_observed_day": present_every_day,
            "intermittently_observed": len(observations) - present_every_day,
            "daily_populations": daily_populations,
            "transitions": transitions,
            "total_appeared": sum(len(item["appeared_symbols"]) for item in transitions),
            "total_disappeared": sum(len(item["disappeared_symbols"]) for item in transitions),
            "total_bucket_changes": sum(len(item["bucket_changes"]) for item in transitions),
            "changes_membership_decisions": False,
            "real_order_submission": False,
        },
        "symbols": results,
        "authority": {
            "deploy_collector": False,
            "change_core_membership": False,
            "change_strategy": False,
            "change_forward_gates": False,
            "real_order_submission": False,
        },
    }
