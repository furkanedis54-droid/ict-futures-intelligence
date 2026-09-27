from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3

import pytest

from adapters.binance_derivatives_sidecar import (
    PublicPayload,
    WeightedRateBudget,
    parse_instrument_snapshots,
    parse_latest_closed_kline,
    parse_latest_open_interest,
    parse_premium_snapshots,
)
from adapters.derivatives_sidecar_store import DerivativesSidecarStore
from data.derivative_observations import (
    FundingSettlement,
    OpenInterest5m,
    PerpetualKline5m,
)
from scripts.run_derivatives_sidecar import (
    create_verified_backup,
    derive_closed_backup_cutoff_attestation,
    load_policy,
    recover_missing_panels,
    recovery_targets,
    target_boundary,
)


UTC = timezone.utc


def _payload(path: str, value: object, received_at: datetime) -> PublicPayload:
    return PublicPayload(
        path=path,
        query="",
        requested_at=received_at - timedelta(milliseconds=10),
        received_at=received_at,
        content_type="application/json",
        body=json.dumps(value, separators=(",", ":")).encode(),
    )


def test_weighted_budget_waits_until_oldest_weight_expires() -> None:
    clock = [0.0]
    sleeps: list[float] = []

    def monotonic() -> float:
        return clock[0]

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    budget = WeightedRateBudget(10, 60, monotonic=monotonic, sleeper=sleep)
    budget.acquire(7)
    budget.acquire(3)
    budget.acquire(1)

    assert sleeps == [60.0]


def test_parsers_preserve_exchange_and_availability_times() -> None:
    received = datetime(2026, 9, 26, 12, 5, 2, tzinfo=UTC)
    open_at = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    close_ms = int((open_at + timedelta(minutes=5) - timedelta(milliseconds=1)).timestamp() * 1000)
    kline_payload = _payload("/fapi/v1/klines", [[
        int(open_at.timestamp() * 1000), "100", "102", "99", "101", "12",
        close_ms, "1212", 42, "7", "707", "0",
    ]], received)
    kline = parse_latest_closed_kline("BTCUSDT", kline_payload, now=received)
    assert kline.event_at == open_at
    assert kline.available_at == open_at + timedelta(minutes=5)
    assert kline.received_at == received
    assert kline.quote_volume == Decimal("1212")
    assert kline.taker_buy_quote == Decimal("707")

    oi_payload = _payload("/futures/data/openInterestHist", [{
        "symbol": "BTCUSDT", "sumOpenInterest": "123.4",
        "sumOpenInterestValue": "456.7",
        "timestamp": int((open_at + timedelta(minutes=5)).timestamp() * 1000),
    }], received)
    oi = parse_latest_open_interest(
        "BTCUSDT", oi_payload, expected_event_at=open_at + timedelta(minutes=5)
    )
    assert oi.event_at == open_at + timedelta(minutes=5)
    assert oi.available_at == received
    assert oi.contracts == Decimal("123.4")

    with pytest.raises(ValueError, match="exact open-interest boundary"):
        parse_latest_open_interest(
            "BTCUSDT", oi_payload, expected_event_at=open_at + timedelta(minutes=10)
        )


def test_bulk_metadata_keeps_ineligible_cohort_member_without_replacement() -> None:
    received = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    exchange = _payload("/fapi/v1/exchangeInfo", {"symbols": [{
        "symbol": "BTCUSDT", "status": "TRADING", "contractType": "PERPETUAL",
        "quoteAsset": "USDT", "onboardDate": 1_600_000_000_000,
        "deliveryDate": 4_133_404_800_000,
        "filters": [
            {"filterType": "PRICE_FILTER", "tickSize": "0.10"},
            {"filterType": "LOT_SIZE", "stepSize": "0.001"},
            {"filterType": "MIN_NOTIONAL", "notional": "5"},
        ],
    }]}, received)
    instruments = parse_instrument_snapshots(
        exchange, ("BTCUSDT", "STGUSDT"), snapshot_at=received.replace(hour=0)
    )
    assert [(item.symbol, item.eligible) for item in instruments] == [
        ("BTCUSDT", True), ("STGUSDT", False)
    ]

    premium = _payload("/fapi/v1/premiumIndex", [{
        "symbol": "BTCUSDT", "markPrice": "101", "indexPrice": "100",
        "lastFundingRate": "0.0001", "interestRate": "0.0001",
        "nextFundingTime": int((received + timedelta(hours=4)).timestamp() * 1000),
        "time": int(received.timestamp() * 1000),
    }], received)
    values = parse_premium_snapshots(premium, {"BTCUSDT"})
    assert values[0].basis == Decimal("1")


def test_store_is_append_only_and_rejects_fact_rewrite(tmp_path: Path) -> None:
    received = datetime(2026, 9, 26, 12, 5, 2, tzinfo=UTC)
    body = b"[]"
    payload = PublicPayload(
        path="/fapi/v1/klines", query="symbol=BTCUSDT",
        requested_at=received, received_at=received,
        content_type="application/json", body=body,
    )
    common = dict(
        symbol="BTCUSDT", event_at=received - timedelta(minutes=5, seconds=2),
        received_at=received, available_at=received - timedelta(seconds=2),
        raw_sha256=hashlib.sha256(body).hexdigest(), open=Decimal("100"),
        high=Decimal("102"), low=Decimal("99"), base_volume=Decimal("1"),
        quote_volume=Decimal("100"), trade_count=3,
        taker_buy_base=Decimal("0.4"), taker_buy_quote=Decimal("40"),
    )
    with DerivativesSidecarStore(tmp_path / "sidecar.sqlite3") as store:
        store.store_raw("KLINE_5M", payload)
        first = PerpetualKline5m(close=Decimal("101"), **common)
        assert store.insert_kline(first) is True
        assert store.insert_kline(first) is False
        with pytest.raises(ValueError, match="immutable fact conflict"):
            store.insert_kline(PerpetualKline5m(close=Decimal("100.5"), **common))
        store.commit()
        assert store.quick_check() == "ok"
        health = store.health(cohort_size=2, eligible_size=1)
        assert health["database_size_bytes"] >= (tmp_path / "sidecar.sqlite3").stat().st_size


def test_policy_fails_closed_on_authority_and_pins_cohort(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    config = tmp_path / "config.json"
    base = {
        "policy_version": "derivatives-observation-sidecar-v1",
        "authority": "OBSERVATION_ONLY",
        "cohort_manifest": str(manifest),
        "cohort_manifest_sha256": digest,
        "database_path": "data/sidecar.sqlite3", "lock_path": "data/sidecar.lock",
        "heartbeat_path": "artifacts/heartbeat.json",
        "backup_directory": "data/backups", "backup_status_path": "artifacts/backup.json",
        "poll_interval_seconds": 300, "boundary_delay_seconds": 20,
        "request_timeout_seconds": 10, "request_max_attempts": 4,
        "request_weight_capacity": 600, "request_weight_window_seconds": 60,
        "backup_retention_count": 14, "strategy_decisions": False,
        "recovery_floor_target_at": "2026-09-26T14:00:00+00:00",
        "recovery_lookback_intervals": 12,
        "recovery_max_targets_per_cycle": 1,
        "telegram_mutation": False, "real_order_submission": False,
    }
    config.write_text(json.dumps(base), encoding="utf-8")
    assert load_policy(tmp_path, config).authority == "OBSERVATION_ONLY"
    for forbidden in ("strategy_decisions", "telegram_mutation", "real_order_submission"):
        changed = {**base, forbidden: True}
        config.write_text(json.dumps(changed), encoding="utf-8")
        with pytest.raises(ValueError, match=forbidden):
            load_policy(tmp_path, config)

    config.write_text(
        json.dumps({**base, "recovery_floor_target_at": "2026-09-26T14:00:00"}),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="must include a UTC offset"):
        load_policy(tmp_path, config)


def test_target_boundary_is_last_fully_closed_five_minute_open() -> None:
    assert target_boundary(datetime(2026, 9, 26, 12, 7, 19, tzinfo=UTC)) == datetime(
        2026, 9, 26, 12, 0, tzinfo=UTC
    )


def test_recovery_targets_are_bounded_oldest_first() -> None:
    through = datetime(2026, 9, 26, 12, 15, tzinfo=UTC)
    assert recovery_targets(through, lookback_intervals=3) == (
        datetime(2026, 9, 26, 12, 5, tzinfo=UTC),
        datetime(2026, 9, 26, 12, 10, tzinfo=UTC),
        datetime(2026, 9, 26, 12, 15, tzinfo=UTC),
    )


def test_recovery_targets_respect_forward_floor_during_long_outage() -> None:
    floor = datetime(2026, 9, 26, 14, 0, tzinfo=UTC)
    through = datetime(2026, 9, 27, 6, 35, tzinfo=UTC)
    targets = recovery_targets(
        through,
        lookback_intervals=8640,
        floor_target_at=floor,
    )

    assert targets[0] == floor
    assert targets[-1] == through
    assert len(targets) == 200


def test_recovery_targets_never_cross_floor_when_floor_is_in_future() -> None:
    through = datetime(2026, 9, 26, 12, 15, tzinfo=UTC)
    assert recovery_targets(
        through,
        lookback_intervals=8640,
        floor_target_at=through + timedelta(minutes=5),
    ) == ()


def test_store_finds_missing_panel_symbols_with_oi_boundary_offset(
    tmp_path: Path,
) -> None:
    target = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    received = target + timedelta(minutes=11)
    payload = PublicPayload(
        path="/futures/data/openInterestHist",
        query="symbol=BTCUSDT",
        requested_at=received,
        received_at=received,
        content_type="application/json",
        body=b"[]",
    )
    with DerivativesSidecarStore(tmp_path / "sidecar.sqlite3") as store:
        store.store_raw("OPEN_INTEREST_5M", payload)
        store.insert_open_interest(OpenInterest5m(
            symbol="BTCUSDT",
            event_at=target + timedelta(minutes=5),
            received_at=received,
            available_at=received,
            raw_sha256=payload.sha256,
            contracts=Decimal("1"),
            quote_value=Decimal("100"),
        ))
        assert store.missing_panel_symbols(
            family="OPEN_INTEREST_5M",
            target_event_at=target,
            eligible_symbols=("BTCUSDT", "ETHUSDT"),
        ) == ("ETHUSDT",)


def test_bounded_catchup_marks_late_facts_recovered_and_reconciles_gaps(
    tmp_path: Path,
) -> None:
    target = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    received = target + timedelta(minutes=11)

    class Client:
        def closed_klines(self, symbol: str, *, event_at: datetime) -> PublicPayload:
            close_ms = int(
                (event_at + timedelta(minutes=5) - timedelta(milliseconds=1))
                .timestamp() * 1000
            )
            return _payload("/fapi/v1/klines", [[
                int(event_at.timestamp() * 1000), "100", "102", "99", "101", "12",
                close_ms, "1212", 42, "7", "707", "0",
            ]], received)

        def open_interest_history(
            self, symbol: str, *, event_at: datetime
        ) -> PublicPayload:
            return _payload("/futures/data/openInterestHist", [{
                "symbol": symbol,
                "sumOpenInterest": "123.4",
                "sumOpenInterestValue": "456.7",
                "timestamp": int(event_at.timestamp() * 1000),
            }], received)

    with DerivativesSidecarStore(tmp_path / "sidecar.sqlite3") as store:
        result = recover_missing_panels(
            store=store,
            client=Client(),
            eligible=("BTCUSDT",),
            now=received,
            floor_target_at=target - timedelta(minutes=5),
            lookback_intervals=2,
            max_targets_per_cycle=1,
        )

        assert result["missing_target_count"] == 1
        assert result["recovered_fact_count"] == 2
        assert result["failure_count"] == 0
        assert result["floor_target_at"] == (
            target - timedelta(minutes=5)
        ).isoformat()
        kline = store.connection.execute(
            "SELECT event_at,quality,available_at FROM perpetual_klines_5m"
        ).fetchone()
        oi = store.connection.execute(
            "SELECT event_at,quality,available_at FROM open_interest_5m"
        ).fetchone()
        assert kline["event_at"] == (target - timedelta(minutes=5)).isoformat()
        assert oi["event_at"] == target.isoformat()
        assert kline["quality"] == "RECOVERED"
        assert kline["available_at"] == received.isoformat()
        assert oi["quality"] == "RECOVERED"
        assert oi["available_at"] == received.isoformat()
        events = store.connection.execute(
            "SELECT family,expected_event_at,event_type FROM collection_gap_events "
            "ORDER BY family,event_type"
        ).fetchall()
        assert len(events) == 4
        assert {row["event_type"] for row in events} == {"DETECTED", "RECOVERED"}
        assert store.health(cohort_size=1, eligible_size=1)[
            "unresolved_gap_count"
        ] == 0


def test_backup_is_restore_ready_and_leaves_no_temp_sidecars(tmp_path: Path) -> None:
    source = tmp_path / "sidecar.sqlite3"
    with DerivativesSidecarStore(source) as store:
        store.commit()
    status = create_verified_backup(
        source,
        tmp_path / "backups",
        tmp_path / "backup-status.json",
        now=datetime(2026, 9, 26, 12, 0, tzinfo=UTC),
        retention_count=2,
        operational_epoch_target_at=datetime(2026, 9, 26, 12, 0, tzinfo=UTC),
        interval_seconds=300,
    )
    assert status["status"] == "VERIFIED"
    assert status["schema_version"] == 2
    assert status["restore_probe"] == "PASS"
    assert status["cutoff_attestation_source"] == "CLOSED_BACKUP_CONTENT_V1"
    assert status["input_cutoff"] is None
    assert not list((tmp_path / "backups").glob("*.tmp-*"))


def test_closed_backup_cutoff_uses_its_own_complete_causal_panel() -> None:
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript(
        """
        CREATE TABLE instrument_snapshots (
            symbol TEXT, snapshot_at TEXT, available_at TEXT,
            received_at TEXT, eligible INTEGER
        );
        CREATE TABLE perpetual_klines_5m (
            symbol TEXT, event_at TEXT, available_at TEXT,
            received_at TEXT, quality TEXT
        );
        CREATE TABLE open_interest_5m (
            symbol TEXT, event_at TEXT, available_at TEXT,
            received_at TEXT, quality TEXT
        );
        CREATE TABLE funding_settlements (symbol TEXT, event_at TEXT);
        CREATE TABLE collection_gap_events (
            family TEXT, symbol TEXT, expected_event_at TEXT, event_type TEXT
        );
        """
    )
    epoch = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    snapshot_at = datetime(2026, 9, 26, 0, 0, tzinfo=UTC).isoformat()
    for symbol in ("AAAUSDT", "BBBUSDT"):
        connection.execute(
            "INSERT INTO instrument_snapshots VALUES (?,?,?,?,1)",
            (symbol, snapshot_at, snapshot_at, snapshot_at),
        )
    for index, target in enumerate((epoch, epoch + timedelta(minutes=5))):
        quality = "RECOVERED" if index == 0 else "LIVE"
        for offset, symbol in enumerate(("AAAUSDT", "BBBUSDT"), start=1):
            available = target + timedelta(minutes=5)
            received = available + timedelta(seconds=offset)
            connection.execute(
                "INSERT INTO perpetual_klines_5m VALUES (?,?,?,?,?)",
                (
                    symbol,
                    target.isoformat(),
                    available.isoformat(),
                    received.isoformat(),
                    quality,
                ),
            )
            oi_event = target + timedelta(minutes=5)
            oi_received = oi_event + timedelta(seconds=offset + 1)
            connection.execute(
                "INSERT INTO open_interest_5m VALUES (?,?,?,?,?)",
                (
                    symbol,
                    oi_event.isoformat(),
                    oi_received.isoformat(),
                    oi_received.isoformat(),
                    quality,
                ),
            )
    connection.executemany(
        "INSERT INTO funding_settlements VALUES (?,?)",
        [
            ("AAAUSDT", epoch.isoformat()),
            ("AAAUSDT", (epoch + timedelta(hours=8)).isoformat()),
            ("BBBUSDT", epoch.isoformat()),
        ],
    )
    result = derive_closed_backup_cutoff_attestation(
        connection,
        operational_epoch_target_at=epoch,
        interval_seconds=300,
    )
    connection.close()

    assert result["panel_target_at"] == (epoch + timedelta(minutes=5)).isoformat()
    assert result["input_cutoff"] == (
        epoch + timedelta(minutes=10, seconds=3)
    ).isoformat()
    assert result["eligible_symbol_count"] == 2
    assert result["minimum_contiguous_oi_panels"] == 2
    assert result["minimum_candidate_volume_bars"] == 2
    assert result["minimum_raw_funding_settlements"] == 1
    assert result["contiguous_live_hours"] == pytest.approx(5 / 60)
    assert result["unresolved_gaps"] == 0


def test_gap_recovery_is_append_only_and_idempotent(tmp_path: Path) -> None:
    event_at = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
    with DerivativesSidecarStore(tmp_path / "sidecar.sqlite3") as store:
        store.record_gap(
            family="OPEN_INTEREST_5M", symbol="BTCUSDT",
            expected_event_at=event_at, occurred_at=event_at + timedelta(minutes=1),
            reason_code="REQUEST_OR_PARSE_FAILED",
        )
        store.record_recovery(
            family="OPEN_INTEREST_5M", symbol="BTCUSDT", event_at=event_at,
            occurred_at=event_at + timedelta(minutes=2),
        )
        store.record_recovery(
            family="OPEN_INTEREST_5M", symbol="BTCUSDT", event_at=event_at,
            occurred_at=event_at + timedelta(minutes=3),
        )
        store.commit()
        rows = store.connection.execute(
            "SELECT event_type FROM collection_gap_events ORDER BY id"
        ).fetchall()
        assert [row["event_type"] for row in rows] == ["DETECTED", "RECOVERED"]
        assert store.health(cohort_size=1, eligible_size=1)["unresolved_gap_count"] == 0


def test_repeated_delivery_preserves_first_provenance_without_fact_conflict(
    tmp_path: Path,
) -> None:
    event_at = datetime(2026, 9, 26, 8, 0, tzinfo=UTC)
    first_received = event_at + timedelta(minutes=1)
    second_received = event_at + timedelta(hours=1)
    first_payload = _payload("/fapi/v1/fundingRate", [{"version": 1}], first_received)
    second_payload = _payload("/fapi/v1/fundingRate", [{"version": 2}], second_received)
    with DerivativesSidecarStore(tmp_path / "sidecar.sqlite3") as store:
        store.store_raw("FUNDING_SETTLEMENT", first_payload)
        first = FundingSettlement(
            symbol="BTCUSDT", event_at=event_at, received_at=first_received,
            available_at=first_received, raw_sha256=first_payload.sha256,
            funding_rate=Decimal("0.0001"), mark_price=Decimal("65000"),
        )
        assert store.insert_funding(first) is True
        store.store_raw("FUNDING_SETTLEMENT", second_payload)
        repeated = FundingSettlement(
            symbol="BTCUSDT", event_at=event_at, received_at=second_received,
            available_at=second_received, raw_sha256=second_payload.sha256,
            funding_rate=Decimal("0.0001"), mark_price=Decimal("65000"),
        )
        assert store.insert_funding(repeated) is False
        row = store.connection.execute(
            "SELECT received_at, raw_sha256 FROM funding_settlements"
        ).fetchone()
        assert row["received_at"] == first_received.isoformat()
        assert row["raw_sha256"] == first_payload.sha256
        changed = FundingSettlement(
            symbol="BTCUSDT", event_at=event_at, received_at=second_received,
            available_at=second_received, raw_sha256=second_payload.sha256,
            funding_rate=Decimal("0.0002"), mark_price=Decimal("65000"),
        )
        with pytest.raises(ValueError, match="immutable fact conflict"):
            store.insert_funding(changed)
