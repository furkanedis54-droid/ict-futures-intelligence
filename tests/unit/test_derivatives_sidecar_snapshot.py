from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import pytest

from adapters.binance_derivatives_sidecar import PublicPayload
from adapters.derivatives_sidecar_snapshot import (
    SnapshotResourceLimits,
    load_cutoff_snapshot,
)
from adapters.derivatives_sidecar_store import DerivativesSidecarStore
from data.derivative_observations import (
    FundingSettlement,
    InstrumentSnapshot,
    OpenInterest5m,
    PerpetualKline5m,
    PremiumSnapshot,
)
from scripts.derivative_crowding_blind_adapter import make_sidecar_record_loader
from scripts.validate_derivative_crowding_blind_preflight import CONTRACT_PATH
import json


UTC = timezone.utc
def _payload(received_at):
    return PublicPayload(
        path="/synthetic",
        query="",
        requested_at=received_at - timedelta(seconds=1),
        received_at=received_at,
        content_type="application/json",
        body=b"synthetic-sidecar-snapshot",
    )


def _populate(path: Path):
    event = datetime(2026, 1, 1, tzinfo=UTC)
    received = event + timedelta(minutes=6)
    payload = _payload(received)
    raw = payload.sha256
    with DerivativesSidecarStore(path) as store:
        store.store_raw("SYNTHETIC", payload)
        for symbol in ("ETHUSDT", "BTCUSDT"):
            store.insert_kline(PerpetualKline5m(
                symbol=symbol, event_at=event, available_at=event + timedelta(minutes=5),
                received_at=received, raw_sha256=raw, open=Decimal("100"),
                high=Decimal("102"), low=Decimal("99"), close=Decimal("101"),
                base_volume=Decimal("10"), quote_volume=Decimal("1000"),
                trade_count=5, taker_buy_base=Decimal("6"),
                taker_buy_quote=Decimal("600"),
            ))
            store.insert_open_interest(OpenInterest5m(
                symbol=symbol, event_at=event + timedelta(minutes=5),
                available_at=received, received_at=received, raw_sha256=raw,
                contracts=Decimal("1000"), quote_value=Decimal("101000"),
            ))
            store.insert_premium(PremiumSnapshot(
                symbol=symbol, event_at=event + timedelta(minutes=5),
                available_at=received, received_at=received, raw_sha256=raw,
                mark_price=Decimal("101"), index_price=Decimal("100.9"),
                basis=Decimal("0.1"), indicative_funding_rate=Decimal("0.0001"),
                interest_rate=Decimal("0.0001"),
                next_funding_at=event + timedelta(hours=8),
            ))
            store.insert_funding(FundingSettlement(
                symbol=symbol, event_at=event, available_at=received,
                received_at=received, raw_sha256=raw,
                funding_rate=Decimal("0.0001"), mark_price=Decimal("101"),
            ))
            store.insert_instrument(InstrumentSnapshot(
                symbol=symbol, snapshot_at=event, available_at=received,
                received_at=received, status="TRADING", eligible=True,
                onboard_at=event - timedelta(days=1000), delivery_at=None,
                tick_size=Decimal("0.1"), quantity_step=Decimal("0.001"),
                minimum_notional=Decimal("5"), raw_sha256=raw,
            ))

        late_received = event + timedelta(minutes=16)
        late_payload = _payload(late_received)
        store.store_raw("SYNTHETIC_LATE", late_payload)
        store.insert_kline(PerpetualKline5m(
            symbol="BTCUSDT", event_at=event + timedelta(minutes=5),
            available_at=event + timedelta(minutes=10), received_at=late_received,
            raw_sha256=late_payload.sha256, quality="RECOVERED",
            open=Decimal("101"), high=Decimal("103"), low=Decimal("100"),
            close=Decimal("102"), base_volume=Decimal("11"),
            quote_volume=Decimal("1100"), trade_count=6,
            taker_buy_base=Decimal("7"), taker_buy_quote=Decimal("700"),
        ))
        store.commit()
    return event


def _directory():
    Path("artifacts").mkdir(exist_ok=True)
    return TemporaryDirectory(dir="artifacts")


def test_snapshot_is_read_only_typed_cutoff_bound_and_deterministic():
    with _directory() as directory:
        path = Path(directory) / "sidecar.sqlite3"
        event = _populate(path)
        before = path.read_bytes()
        snapshot = load_cutoff_snapshot(
            path,
            cutoff_at=event + timedelta(minutes=10),
            cohort=("BTCUSDT",),
        )
        assert path.read_bytes() == before
        assert snapshot.quick_check == "ok"
        assert snapshot.cohort == ("BTCUSDT",)
        assert len(snapshot.klines) == 1
        assert len(snapshot.open_interest) == 1
        assert len(snapshot.premiums) == 1
        assert len(snapshot.funding) == 1
        assert len(snapshot.instruments) == 1
        assert snapshot.klines[0].symbol == "BTCUSDT"
        assert snapshot.klines[0].close == Decimal("101")
        assert snapshot.symbols_without_instrument_snapshot == ()
        repeated = load_cutoff_snapshot(
            path,
            cutoff_at=event + timedelta(minutes=10),
            cohort=("BTCUSDT",),
        )
        assert repeated == snapshot


def test_snapshot_excludes_late_received_fact_even_when_market_event_is_past():
    with _directory() as directory:
        path = Path(directory) / "sidecar.sqlite3"
        event = _populate(path)
        early = load_cutoff_snapshot(
            path, cutoff_at=event + timedelta(minutes=10), cohort=("BTCUSDT",)
        )
        late = load_cutoff_snapshot(
            path, cutoff_at=event + timedelta(minutes=20), cohort=("BTCUSDT",)
        )
        assert len(early.klines) == 1
        assert len(late.klines) == 2
        assert late.klines[1].quality == "RECOVERED"


def test_snapshot_reports_missing_instrument_without_replacing_symbol():
    with _directory() as directory:
        path = Path(directory) / "sidecar.sqlite3"
        event = _populate(path)
        snapshot = load_cutoff_snapshot(
            path,
            cutoff_at=event + timedelta(minutes=10),
            cohort=("BTCUSDT", "STGUSDT"),
        )
        assert snapshot.cohort == ("BTCUSDT", "STGUSDT")
        assert snapshot.symbols_without_instrument_snapshot == ("STGUSDT",)


def test_snapshot_fails_closed_on_semantic_tamper_or_schema_mismatch():
    with _directory() as directory:
        path = Path(directory) / "sidecar.sqlite3"
        event = _populate(path)
        connection = sqlite3.connect(path)
        connection.execute(
            "UPDATE perpetual_klines_5m SET close='999' WHERE symbol='BTCUSDT'"
        )
        connection.commit()
        connection.close()
        with pytest.raises(ValueError, match="semantic fact hash mismatch"):
            load_cutoff_snapshot(
                path, cutoff_at=event + timedelta(minutes=10), cohort=("BTCUSDT",)
            )

    with _directory() as directory:
        path = Path(directory) / "sidecar.sqlite3"
        event = _populate(path)
        connection = sqlite3.connect(path)
        connection.execute("PRAGMA user_version=999")
        connection.close()
        with pytest.raises(ValueError, match="schema version mismatch"):
            load_cutoff_snapshot(
                path, cutoff_at=event + timedelta(minutes=10), cohort=("BTCUSDT",)
            )

    with _directory() as directory:
        path = Path(directory) / "sidecar.sqlite3"
        event = _populate(path)
        connection = sqlite3.connect(path)
        connection.execute("DELETE FROM raw_payloads")
        connection.commit()
        connection.close()
        with pytest.raises(ValueError, match="foreign-key integrity"):
            load_cutoff_snapshot(
                path, cutoff_at=event + timedelta(minutes=10), cohort=("BTCUSDT",)
            )


def test_locked_loader_boundary_projects_snapshot_before_annotation():
    with _directory() as directory:
        path = Path(directory) / "sidecar.sqlite3"
        event = _populate(path)
        seen = []

        def annotator(snapshot):
            seen.append(snapshot)
            return ()

        contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
        loader = make_sidecar_record_loader(
            database_path=path,
            cutoff_at=event + timedelta(minutes=10),
            cohort=("BTCUSDT",),
            contract=contract,
            annotator=annotator,
        )
        batch = loader()
        assert batch.records == ()
        assert batch.input_cutoff == (event + timedelta(minutes=10)).isoformat()
        assert len(batch.database_sha256) == 64
        assert len(seen) == 1
        assert len(seen[0].klines) == 1
        assert seen[0].observation_only is True


def test_snapshot_resource_limits_fail_before_oversized_facts_are_materialized():
    with _directory() as directory:
        path = Path(directory) / "sidecar.sqlite3"
        event = _populate(path)
        with pytest.raises(ValueError, match="fact family exceeds resource ceiling"):
            load_cutoff_snapshot(
                path,
                cutoff_at=event + timedelta(minutes=10),
                cohort=("ETHUSDT", "BTCUSDT"),
                resource_limits=SnapshotResourceLimits(maximum_klines=1),
            )
        with pytest.raises(ValueError, match="database exceeds"):
            load_cutoff_snapshot(
                path,
                cutoff_at=event + timedelta(minutes=10),
                cohort=("BTCUSDT",),
                resource_limits=SnapshotResourceLimits(maximum_database_bytes=1),
            )
