from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from data.vps_staging_evidence import build_staging_evidence
from data.vps_staging_comparison import evaluate_staging_comparison


UTC = timezone.utc
START = datetime(2026, 10, 1, 0, 0, tzinfo=UTC)
END = START + timedelta(hours=2)
REVISION = "a" * 40


def policy() -> dict:
    return {
        "schema_version": 1,
        "policy_version": "vps-staging-evidence-v1",
        "authority": "READ_ONLY_STAGING_EVIDENCE",
        "window_seconds": 7200,
        "htf_interval_seconds": 3600,
        "derivatives_interval_seconds": 300,
        "expected_htf_symbol_count": 2,
        "expected_derivative_eligible_count": 1,
        "heartbeat_fresh_seconds": 900,
        "backup_fresh_seconds": 93600,
        "observation_only": True,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }


def health() -> dict:
    return {
        "shadow_status": "FRESH",
        "strategy_status": "FRESH",
        "derivatives_status": "FRESH",
        "database_quick_check": "ok",
        "backup_status": "VERIFIED",
        "unresolved_gap_count": 0,
        "http_418_count": 0,
        "http_429_count": 0,
        "terminal_failure_count": 0,
        "absolute_clock_offset_seconds": 0.5,
    }


def inputs() -> dict:
    market = []
    strategy = []
    klines = []
    oi = []
    for index in (1, 2):
        stamp = START + timedelta(hours=index)
        for symbol in ("AAAUSDT", "BBBUSDT"):
            market.append(
                {
                    "symbol": symbol,
                    "event_time": stamp.isoformat(),
                    "previous_close": 1.0,
                    "close": 1.1,
                    "return_fraction": 0.1,
                    "quality": "LIVE",
                    "policy_version": "returns-v1",
                    "observed_at": "ignored",
                }
            )
            strategy.append(
                {
                    "symbol": symbol,
                    "event_time": stamp.isoformat(),
                    "quality": "LIVE",
                    "status": "EVALUATED",
                    "reason_code": "NO_SIGNAL",
                    "active_candidate_count": 0,
                    "new_entry_gap_count": 0,
                    "generated_signal_count": 0,
                    "error_type": None,
                    "strategy_policy_version": "strategy-v1",
                    "policy_version": "liveness-v1",
                }
            )
    for index in range(1, 25):
        stamp = START + timedelta(minutes=5 * index)
        klines.append(
            {
                "symbol": "AAAUSDT",
                "event_at": stamp.isoformat(),
                "open": "1", "high": "2", "low": "0.5", "close": "1.5",
                "base_volume": "10", "quote_volume": "15", "trade_count": 3,
                "taker_buy_base": "6", "taker_buy_quote": "9",
                "quality": "LIVE", "fact_sha256": "b" * 64,
            }
        )
        oi.append(
            {
                "symbol": "AAAUSDT",
                "event_at": (stamp + timedelta(minutes=5)).isoformat(),
                "contracts": "12", "quote_value": "18", "quality": "LIVE",
                "fact_sha256": "c" * 64,
            }
        )
    return {
        "htf_market_rows": market,
        "strategy_rows": strategy,
        "derivative_kline_rows": klines,
        "derivative_oi_rows": oi,
        "htf_symbols": ("AAAUSDT", "BBBUSDT"),
        "derivative_symbols": ("AAAUSDT",),
    }


def build(**overrides) -> dict:
    arguments = {
        "role": "LOCAL_CANONICAL",
        "host_id": "local-host",
        "revision": REVISION,
        "window_started_at": START,
        "window_ended_at": END,
        "health": health(),
        "policy": policy(),
        "generated_at": END + timedelta(minutes=1),
        **inputs(),
    }
    arguments.update(overrides)
    return build_staging_evidence(**arguments)


def test_valid_evidence_has_exact_panels_and_no_authority() -> None:
    result = build()
    assert result["coverage"] == {
        "htf_symbol_count": 2,
        "derivative_eligible_count": 1,
        "htf_live_panel_count": 2,
        "derivative_live_panel_count": 24,
        "htf_recovered_panel_count": 0,
        "derivative_recovered_panel_count": 0,
    }
    assert len(result["digests"]["htf_market"]) == 2
    assert len(result["digests"]["strategy"]) == 2
    assert len(result["digests"]["derivatives"]) == 24
    assert result["authority"]["canonical_write"] is True
    assert result["authority"]["real_orders"] is False


def test_vps_role_is_noncanonical() -> None:
    result = build(role="VPS_NON_CANONICAL", host_id="vps-host")
    assert result["authority"]["canonical_write"] is False


def test_digest_is_independent_of_row_order_and_arrival_metadata() -> None:
    source = inputs()
    baseline = build(**source)
    changed = deepcopy(source)
    changed["htf_market_rows"].reverse()
    changed["strategy_rows"].reverse()
    for row in changed["htf_market_rows"]:
        row["observed_at"] = "different-arrival"
    assert build(**changed)["digests"] == baseline["digests"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("role", "CANONICAL"),
        ("host_id", ""),
        ("revision", "short"),
        ("window_ended_at", END + timedelta(hours=1)),
        ("window_started_at", START + timedelta(minutes=1)),
    ],
)
def test_identity_and_window_fail_closed(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        build(**{field: value})


@pytest.mark.parametrize(
    "family",
    (
        "htf_market_rows",
        "strategy_rows",
        "derivative_kline_rows",
        "derivative_oi_rows",
    ),
)
def test_missing_panel_row_fails_closed(family: str) -> None:
    changed = inputs()
    changed[family] = changed[family][1:]
    with pytest.raises(ValueError, match="frozen universe"):
        build(**changed)


@pytest.mark.parametrize(
    "family",
    (
        "htf_market_rows",
        "strategy_rows",
        "derivative_kline_rows",
        "derivative_oi_rows",
    ),
)
def test_recovered_row_fails_closed(family: str) -> None:
    changed = inputs()
    changed[family][0]["quality"] = "RECOVERED"
    with pytest.raises(ValueError, match="non-LIVE"):
        build(**changed)


def test_duplicate_symbol_panel_fails_closed() -> None:
    changed = inputs()
    changed["strategy_rows"].append(dict(changed["strategy_rows"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        build(**changed)


def test_unsafe_health_fails_closed() -> None:
    unsafe = health()
    unsafe["database_quick_check"] = "corrupt"
    with pytest.raises(ValueError, match="database_quick_check"):
        build(health=unsafe)


def test_policy_rejects_authority_expansion() -> None:
    unsafe = policy()
    unsafe["real_orders"] = True
    with pytest.raises(ValueError, match="real_orders"):
        build(policy=unsafe)


def test_two_exported_hosts_pass_the_existing_review_only_gate() -> None:
    local = build()
    vps = build(role="VPS_NON_CANONICAL", host_id="vps-host")
    for evidence in (local, vps):
        evidence["window_attestation"] = {
            "attestation_sha256": "f" * 64,
            "process_identity_continuous": True,
            "restart_counts_continuous": True,
            "request_counters_monotonic": True,
        }
    comparison_policy = {
        "schema_version": 1,
        "policy_version": "vps-staging-comparison-v1",
        "authority": "READ_ONLY_STAGING_COMPARISON",
        "minimum_window_seconds": 7200,
        "expected_htf_symbol_count": 2,
        "expected_derivative_eligible_count": 1,
        "required_htf_live_panels": 2,
        "required_derivative_live_panels": 24,
        "maximum_absolute_clock_offset_seconds": 2.0,
        "maximum_digest_mismatches": 0,
        "maximum_unresolved_gaps": 0,
        "maximum_http_418_count": 0,
        "maximum_http_429_count": 0,
        "maximum_terminal_failure_count": 0,
        "cutover_authorized": False,
        "canonical_role_changed": False,
        "service_stop_authorized": False,
        "data_migration_authorized": False,
        "strategy_decisions_changed": False,
        "paper_orders": False,
        "real_orders": False,
    }
    authority = {
        field: False
        for field in (
            "cutover_authorized", "canonical_role_changed",
            "service_stop_authorized", "data_migration_authorized",
            "strategy_decisions_changed", "paper_orders", "real_orders",
        )
    }
    result = evaluate_staging_comparison(
        local=local,
        vps=vps,
        authority_flags=authority,
        policy=comparison_policy,
        generated_at=END + timedelta(minutes=2),
    )
    assert result["status"] == "READY_FOR_CUTOVER_REVIEW"
    assert result["authority"]["cutover_authorized"] is False


def test_repository_policy_is_observation_only() -> None:
    root = Path(__file__).resolve().parents[2]
    payload = json.loads(
        (root / "configs/operations/vps_staging_evidence_v1.json").read_text(
            encoding="utf-8"
        )
    )
    assert payload["authority"] == "READ_ONLY_STAGING_EVIDENCE"
    assert payload["observation_only"] is True
    assert payload["real_orders"] is False
