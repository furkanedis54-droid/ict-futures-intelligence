from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from data.reliable_universe import (
    build_reliable_universe_census,
    load_reliable_universe_policy,
    plan_provisional_extension_shards,
    project_discovery_capacity,
)


ROOT = Path(__file__).resolve().parents[2]


def _contract(symbol: str, base: str, onboard: str, **changes) -> dict:
    row = {
        "symbol": symbol,
        "baseAsset": base,
        "quoteAsset": "USDT",
        "contractType": "PERPETUAL",
        "status": "TRADING",
        "onboardDate": int(
            datetime.fromisoformat(onboard).replace(tzinfo=timezone.utc).timestamp()
            * 1000
        ),
    }
    row.update(changes)
    return row


def test_census_preserves_core_and_separates_provisional_from_observe_only() -> None:
    policy = load_reliable_universe_policy(
        ROOT / "configs/operations/reliable_altcoin_discovery_v1.json"
    )
    exchange = {"symbols": [
        _contract("BTCUSDT", "BTC", "2020-01-01"),
        _contract("ALTUSDT", "ALT", "2025-01-01"),
        _contract("YOUNGUSDT", "YOUNG", "2026-08-01"),
        _contract("THINUSDT", "THIN", "2024-01-01"),
        _contract("USDCUSDT", "USDC", "2020-01-01"),
        _contract("PAUSEDUSDT", "PAUSED", "2020-01-01", status="BREAK"),
    ]}
    tickers = [
        {"symbol": "BTCUSDT", "quoteVolume": "100000000"},
        {"symbol": "ALTUSDT", "quoteVolume": "20000000"},
        {"symbol": "YOUNGUSDT", "quoteVolume": "30000000"},
        {"symbol": "THINUSDT", "quoteVolume": "1000000"},
        {"symbol": "USDCUSDT", "quoteVolume": "50000000"},
        {"symbol": "PAUSEDUSDT", "quoteVolume": "50000000"},
    ]
    result = build_reliable_universe_census(
        exchange_info=exchange,
        tickers=tickers,
        observed_at=datetime(2026, 9, 29, tzinfo=timezone.utc),
        core_symbols=["BTCUSDT"],
        policy=policy,
    )

    assert result["counts"] == {
        "active_non_stable_usdt_perpetuals": 4,
        "CORE_100_FIXED": 1,
        "PROVISIONAL_EXTENSION": 1,
        "OBSERVE_ONLY": 2,
        "missing_core_symbols": 0,
    }
    rows = {item["symbol"]: item for item in result["symbols"]}
    assert rows["BTCUSDT"]["bucket"] == "CORE_100_FIXED"
    assert rows["ALTUSDT"]["bucket"] == "PROVISIONAL_EXTENSION"
    assert rows["YOUNGUSDT"]["provisional_blockers"] == [
        "LISTING_AGE_INCOMPLETE"
    ]
    assert rows["THINUSDT"]["provisional_blockers"] == [
        "CURRENT_QUOTE_VOLUME_BELOW_PROVISIONAL_FLOOR"
    ]
    assert all(not item["longitudinal_reliability_confirmed"] for item in rows.values())
    assert result["authority"]["real_order_submission"] is False


def test_census_is_deterministic_and_reports_missing_fixed_core() -> None:
    policy = load_reliable_universe_policy(
        ROOT / "configs/operations/reliable_altcoin_discovery_v1.json"
    )
    result = build_reliable_universe_census(
        exchange_info={"symbols": [_contract("ALTUSDT", "ALT", "2025-01-01")]},
        tickers=[{"symbol": "ALTUSDT", "quoteVolume": "5000001"}],
        observed_at=datetime(2026, 9, 29, tzinfo=timezone.utc),
        core_symbols=["BTCUSDT"],
        policy=policy,
    )
    assert result["missing_core_symbols"] == ["BTCUSDT"]
    assert result["counts"]["missing_core_symbols"] == 1


def test_policy_rejects_forward_or_order_authority(tmp_path: Path) -> None:
    source = json.loads(
        (ROOT / "configs/operations/reliable_altcoin_discovery_v1.json").read_text(
            encoding="utf-8"
        )
    )
    source["changes_forward_gates"] = True
    path = tmp_path / "unsafe.json"
    path.write_text(json.dumps(source), encoding="utf-8")
    with pytest.raises(ValueError, match="forbidden authority"):
        load_reliable_universe_policy(path)


def test_policy_rejects_inconsistent_capture_gates(tmp_path: Path) -> None:
    source = json.loads(
        (ROOT / "configs/operations/reliable_altcoin_discovery_v1.json").read_text(
            encoding="utf-8"
        )
    )
    source["longitudinal_admission"]["minimum_depth_capture_rate"] = 0.8
    path = tmp_path / "inconsistent.json"
    path.write_text(json.dumps(source), encoding="utf-8")
    with pytest.raises(ValueError, match="capture gates must match"):
        load_reliable_universe_policy(path)


def test_active_contract_without_ticker_fails_visible() -> None:
    policy = load_reliable_universe_policy(
        ROOT / "configs/operations/reliable_altcoin_discovery_v1.json"
    )
    with pytest.raises(ValueError, match="lacks ticker evidence"):
        build_reliable_universe_census(
            exchange_info={"symbols": [_contract("ALTUSDT", "ALT", "2025-01-01")]},
            tickers=[],
            observed_at=datetime(2026, 9, 29, tzinfo=timezone.utc),
            core_symbols=["BTCUSDT"],
            policy=policy,
        )


def test_capacity_projection_requires_shards_and_respects_weight_budget() -> None:
    projection = project_discovery_capacity(
        {
            "counts": {
                "CORE_100_FIXED": 99,
                "PROVISIONAL_EXTENSION": 137,
            }
        },
        request_weight_capacity=600,
    )
    assert projection["population"]["projected_total"] == 236
    assert projection["streaming"]["minimum_shards"] == 3
    assert projection["startup_public_get"] == {
        "nominal_request_count": 472,
        "nominal_request_weight": 944,
        "conservative_request_weight": 2832,
        "budget_capacity_per_minute": 600,
        "minimum_nominal_budget_windows": 2,
        "minimum_conservative_budget_windows": 5,
        "parallel_burst_authorized": False,
    }
    assert projection["authority"]["deploy_collector"] is False


def test_provisional_shards_are_deterministic_disjoint_and_not_deployed() -> None:
    rows = [
        {"symbol": "BTCUSDT", "bucket": "CORE_100_FIXED"},
        *(
            {"symbol": f"ALT{index:03d}USDT", "bucket": "PROVISIONAL_EXTENSION"}
            for index in range(137)
        ),
        {"symbol": "THINUSDT", "bucket": "OBSERVE_ONLY"},
    ]
    plan = plan_provisional_extension_shards(
        {
            "policy_version": "reliable-altcoin-discovery-v1",
            "observed_at": "2026-09-28T21:18:28+00:00",
            "symbols": rows,
        }
    )
    assert [len(item["symbols"]) for item in plan["shards"]] == [100, 37]
    flattened = [symbol for item in plan["shards"] for symbol in item["symbols"]]
    assert len(flattened) == len(set(flattened)) == 137
    assert "BTCUSDT" not in flattened
    assert "THINUSDT" not in flattened
    assert plan["authority"]["deploy_collector"] is False
