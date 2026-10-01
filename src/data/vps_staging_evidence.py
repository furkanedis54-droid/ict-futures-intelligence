"""Pure construction of deterministic, observation-only staging evidence."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
from typing import Any


_GIT_REVISION = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
_ROLES = frozenset({"LOCAL_CANONICAL", "VPS_NON_CANONICAL"})


def build_staging_evidence(
    *,
    role: str,
    host_id: str,
    revision: str,
    window_started_at: datetime,
    window_ended_at: datetime,
    htf_market_rows: Iterable[Mapping[str, Any]],
    strategy_rows: Iterable[Mapping[str, Any]],
    derivative_kline_rows: Iterable[Mapping[str, Any]],
    derivative_oi_rows: Iterable[Mapping[str, Any]],
    htf_symbols: Sequence[str],
    derivative_symbols: Sequence[str],
    health: Mapping[str, Any],
    policy: Mapping[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    """Build one comparable evidence document or raise on unsafe input."""
    _validate_policy(policy)
    started = _utc(window_started_at)
    ended = _utc(window_ended_at)
    generated = _utc(generated_at)
    if role not in _ROLES:
        raise ValueError("unsupported staging role")
    if not isinstance(host_id, str) or not host_id.strip():
        raise ValueError("host_id must be non-empty")
    if not isinstance(revision, str) or _GIT_REVISION.fullmatch(revision) is None:
        raise ValueError("revision must be a full Git object id")
    if (ended - started).total_seconds() != policy["window_seconds"]:
        raise ValueError("window must match the frozen duration exactly")
    if ended > generated:
        raise ValueError("window cannot end in the future")
    if started.second or started.microsecond or started.minute:
        raise ValueError("window start must be aligned to an exact UTC hour")
    if ended.second or ended.microsecond or ended.minute:
        raise ValueError("window end must be aligned to an exact UTC hour")

    htf_universe = _validate_universe(
        htf_symbols, policy["expected_htf_symbol_count"], "HTF"
    )
    derivative_universe = _validate_universe(
        derivative_symbols,
        policy["expected_derivative_eligible_count"],
        "derivatives",
    )
    htf_times = _panel_times(
        started, ended, policy["htf_interval_seconds"]
    )
    derivative_times = _panel_times(
        started, ended, policy["derivatives_interval_seconds"]
    )

    market_fields = (
        "symbol", "event_time", "previous_close", "close", "return_fraction",
        "quality", "policy_version",
    )
    strategy_fields = (
        "symbol", "event_time", "quality", "status", "reason_code",
        "active_candidate_count", "new_entry_gap_count", "generated_signal_count",
        "error_type", "strategy_policy_version", "policy_version",
    )
    kline_fields = (
        "symbol", "event_at", "open", "high", "low", "close", "base_volume",
        "quote_volume", "trade_count", "taker_buy_base", "taker_buy_quote",
        "quality", "fact_sha256",
    )
    oi_fields = (
        "symbol", "event_at", "contracts", "quote_value", "quality",
        "fact_sha256",
    )

    htf_market = _group_exact_panels(
        htf_market_rows,
        panel_times=htf_times,
        universe=htf_universe,
        timestamp_field="event_time",
        timestamp_shift=timedelta(0),
        fields=market_fields,
        family="htf_market",
    )
    strategy = _group_exact_panels(
        strategy_rows,
        panel_times=htf_times,
        universe=htf_universe,
        timestamp_field="event_time",
        timestamp_shift=timedelta(0),
        fields=strategy_fields,
        family="strategy",
    )
    klines = _group_exact_panels(
        derivative_kline_rows,
        panel_times=derivative_times,
        universe=derivative_universe,
        timestamp_field="event_at",
        timestamp_shift=timedelta(0),
        fields=kline_fields,
        family="derivative_kline",
    )
    open_interest = _group_exact_panels(
        derivative_oi_rows,
        panel_times=derivative_times,
        universe=derivative_universe,
        timestamp_field="event_at",
        timestamp_shift=timedelta(seconds=policy["derivatives_interval_seconds"]),
        fields=oi_fields,
        family="derivative_oi",
    )
    _validate_health(health)

    derivative_digests = {
        stamp: _digest({"kline": klines[stamp], "open_interest": open_interest[stamp]})
        for stamp in klines
    }
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-evidence-v1",
        "generated_at": generated.isoformat(),
        "role": role,
        "host_id": host_id.strip(),
        "code": {"revision": revision},
        "window": {
            "started_at": started.isoformat(),
            "ended_at": ended.isoformat(),
        },
        "coverage": {
            "htf_symbol_count": len(htf_universe),
            "derivative_eligible_count": len(derivative_universe),
            "htf_live_panel_count": len(htf_times),
            "derivative_live_panel_count": len(derivative_times),
            "htf_recovered_panel_count": 0,
            "derivative_recovered_panel_count": 0,
        },
        "health": dict(health),
        "digests": {
            "htf_market": {
                stamp: _digest(rows) for stamp, rows in htf_market.items()
            },
            "strategy": {
                stamp: _digest(rows) for stamp, rows in strategy.items()
            },
            "derivatives": derivative_digests,
        },
        "authority": {
            "observation_only": True,
            "canonical_write": role == "LOCAL_CANONICAL",
            "paper_orders": False,
            "real_orders": False,
            "strategy_decisions_changed": False,
        },
    }


def _group_exact_panels(
    rows: Iterable[Mapping[str, Any]],
    *,
    panel_times: tuple[datetime, ...],
    universe: tuple[str, ...],
    timestamp_field: str,
    timestamp_shift: timedelta,
    fields: tuple[str, ...],
    family: str,
) -> dict[str, list[dict[str, Any]]]:
    expected = set(panel_times)
    grouped: dict[datetime, dict[str, dict[str, Any]]] = {
        stamp: {} for stamp in panel_times
    }
    for source in rows:
        row = dict(source)
        observed = _parse_utc(row.get(timestamp_field))
        panel_time = observed - timestamp_shift
        if panel_time not in expected:
            raise ValueError(f"{family} row lies outside the exact window")
        symbol = row.get("symbol")
        if symbol not in universe:
            raise ValueError(f"{family} contains an unexpected symbol")
        if row.get("quality") != "LIVE":
            raise ValueError(f"{family} contains non-LIVE provenance")
        if symbol in grouped[panel_time]:
            raise ValueError(f"{family} contains a duplicate symbol panel")
        missing = [field for field in fields if field not in row]
        if missing:
            raise ValueError(f"{family} row misses fields: {missing}")
        grouped[panel_time][str(symbol)] = {
            field: _canonical_value(row[field]) for field in fields
        }
    result: dict[str, list[dict[str, Any]]] = {}
    expected_symbols = set(universe)
    for panel_time in panel_times:
        panel = grouped[panel_time]
        if set(panel) != expected_symbols:
            raise ValueError(f"{family} panel does not match the frozen universe")
        result[panel_time.isoformat()] = [panel[symbol] for symbol in universe]
    return result


def _validate_health(health: Mapping[str, Any]) -> None:
    required = {
        "shadow_status": "FRESH",
        "strategy_status": "FRESH",
        "derivatives_status": "FRESH",
        "database_quick_check": "ok",
        "backup_status": "VERIFIED",
    }
    for field, expected in required.items():
        if health.get(field) != expected:
            raise ValueError(f"unsafe health field: {field}")
    for field in (
        "unresolved_gap_count", "http_418_count", "http_429_count",
        "terminal_failure_count",
    ):
        value = health.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError(f"invalid health counter: {field}")
    offset = health.get("absolute_clock_offset_seconds")
    if not isinstance(offset, (int, float)) or isinstance(offset, bool) or offset < 0:
        raise ValueError("invalid absolute clock offset")


def _validate_policy(policy: Mapping[str, Any]) -> None:
    if policy.get("schema_version") != 1:
        raise ValueError("unexpected evidence schema_version")
    if policy.get("policy_version") != "vps-staging-evidence-v1":
        raise ValueError("unexpected evidence policy_version")
    if policy.get("authority") != "READ_ONLY_STAGING_EVIDENCE":
        raise ValueError("evidence authority must remain read only")
    for field in (
        "window_seconds", "htf_interval_seconds", "derivatives_interval_seconds",
        "expected_htf_symbol_count", "expected_derivative_eligible_count",
        "heartbeat_fresh_seconds", "backup_fresh_seconds",
    ):
        value = policy.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"{field} must be a positive integer")
    if policy["window_seconds"] % policy["htf_interval_seconds"]:
        raise ValueError("HTF interval must divide the evidence window")
    if policy["window_seconds"] % policy["derivatives_interval_seconds"]:
        raise ValueError("derivatives interval must divide the evidence window")
    if policy.get("observation_only") is not True:
        raise ValueError("observation_only must remain true")
    for field in ("strategy_decisions_changed", "paper_orders", "real_orders"):
        if policy.get(field) is not False:
            raise ValueError(f"{field} must remain false")


def _validate_universe(
    symbols: Sequence[str], expected_count: int, label: str
) -> tuple[str, ...]:
    normalized = tuple(sorted(symbols))
    if len(normalized) != expected_count or len(set(normalized)) != len(normalized):
        raise ValueError(f"{label} universe count or uniqueness mismatch")
    if any(not isinstance(symbol, str) or not symbol for symbol in normalized):
        raise ValueError(f"{label} universe contains an invalid symbol")
    return normalized


def _panel_times(
    started: datetime, ended: datetime, interval_seconds: int
) -> tuple[datetime, ...]:
    count = int((ended - started).total_seconds() // interval_seconds)
    return tuple(
        started + timedelta(seconds=interval_seconds * index)
        for index in range(1, count + 1)
    )


def _digest(value: Any) -> str:
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _canonical_value(value: Any) -> Any:
    if isinstance(value, bool) or value is None or isinstance(value, (str, int)):
        return value
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise ValueError("non-finite numeric value")
        return format(value, ".17g")
    raise ValueError(f"unsupported evidence value: {type(value).__name__}")


def _parse_utc(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError("timestamp must be a string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return _utc(parsed)


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() != timezone.utc.utcoffset(value):
        raise ValueError("timestamp must use UTC")
    return value
