from __future__ import annotations

import csv
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from research.scalper.config import load_frozen_config
from research.scalper.golden import (
    ENUM_MAPPINGS,
    GoldenDataError,
    GoldenFixtureManifest,
    LEVEL_FIELDS,
    MIN_WARMUP_BARS,
    PAGES,
    SCHEMA_VERSION,
    _series_level_report,
    compare_real_fixture,
    export_canonical_ohlcv_from_tradingview,
    export_normalized_golden,
    file_sha256,
    load_tradingview_page,
    parse_pine_log,
    validate_log_metadata,
    validate_python_run,
)
from research.scalper.models import ParityStatus


UTC = timezone.utc
BASE = datetime(2026, 1, 1, tzinfo=UTC)
CONFIG = load_frozen_config()


def _write_page(path: Path, *, duplicate: bool = False, precision: float = 1.123456789123) -> None:
    headers = ["Time"] + [f"Professional Scalper: P5D_SLOT_{index:02d}" for index in range(1, 13)]
    row = [BASE.isoformat().replace("+00:00", "Z"), precision] + list(range(2, 13))
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(headers)
        writer.writerow(row)
        if duplicate:
            writer.writerow(row)


def _manifest(tmp_path: Path, **changes: object) -> GoldenFixtureManifest:
    defaults: dict[str, object] = {
        "fixture_name": "btc_binance_perp_5m_golden_001",
        "pine_symbol_id": "BINANCE:BTCUSDT.P",
        "data_symbol": "BTCUSDT",
        "market_type": "USDT_PERPETUAL",
        "timeframe": "5m",
        "mintick": 0.1,
        "config_fingerprint": CONFIG.fingerprint,
        "pine_source_commit": "a" * 40,
        "python_engine_commit": "b" * 40,
        "data_start": BASE.isoformat(),
        "comparison_start": (BASE + timedelta(minutes=5 * MIN_WARMUP_BARS)).isoformat(),
        "comparison_end": (BASE + timedelta(minutes=5 * (MIN_WARMUP_BARS + 1))).isoformat(),
        "source_bars": MIN_WARMUP_BARS + 1,
        "warmup_bars": MIN_WARMUP_BARS,
        "compared_bars": 1,
        "tradingview_export_hashes": {},
        "ohlcv_file": "ohlcv.csv",
        "ohlcv_file_hash": "c" * 64,
        "page_files": {page: f"{page.lower()}.csv" for page in PAGES},
        "log_file": "pine.log",
        "pine_log_hash": "d" * 64,
        "export_schema_version": SCHEMA_VERSION,
    }
    defaults.update(changes)
    return GoldenFixtureManifest(**defaults)


def test_page_schema_mapping_and_unrounded_float(tmp_path: Path) -> None:
    path = tmp_path / "core.csv"
    _write_page(path)
    row = load_tradingview_page(path, "CORE")[0]
    assert tuple(name for name in row if name != "chart_time") == PAGES["CORE"]
    assert row["time_close"] == pytest.approx(1.123456789123, abs=1e-15)


def test_missing_slot_and_duplicate_timestamp_are_rejected(tmp_path: Path) -> None:
    missing = tmp_path / "missing.csv"
    missing.write_text("Time,P5D_SLOT_01\n2026-01-01T00:00:00Z,1\n", encoding="utf-8")
    with pytest.raises(GoldenDataError, match="P5D_SLOT_02"):
        load_tradingview_page(missing, "CORE")
    duplicate = tmp_path / "duplicate.csv"
    _write_page(duplicate, duplicate=True)
    with pytest.raises(GoldenDataError, match="duplicate timestamp"):
        load_tradingview_page(duplicate, "CORE")


def test_enum_mappings_are_stable_and_complete() -> None:
    assert ENUM_MAPPINGS["directional_state"] == {"UNCERTAIN": 0, "UP": 1, "DOWN": -1, "RANGE": 2, "PENDING_UP": 3, "PENDING_DOWN": -3}
    assert ENUM_MAPPINGS["outcome"]["AMBIGUOUS"] == 3
    assert set(LEVEL_FIELDS) == {"LEVEL_1_PRIMITIVES", "LEVEL_2_HTF_STRUCTURE", "LEVEL_3_STATE", "LEVEL_4_SETUPS"}


def test_log_parser_restores_exact_id_and_event_codes(tmp_path: Path) -> None:
    path = tmp_path / "pine.log"
    plan = "|".join(["P5D_PLAN", "1", "A~1~2", "1", "1", "2", "10", "1000", "100", "99", "102", "7", "2", "1", "1.8", "1.2", "1.5", "1", "0", "1", "1", "2", "3", "4", "900", "5", "950"])
    path.write_text("prefix P5D_META|BINANCE:BTCUSDT.P|0.1|5|0|" + CONFIG.fingerprint + "\nP5D_SETUP|A_CREATED|A~1~2|1000\n" + plan + "\nP5D_OUTCOME|1|A~1~2|3|11|1300|1\n", encoding="utf-8")
    parsed = parse_pine_log(path)
    assert parsed["plans"][0]["plan_id"] == "A|1|2"
    assert parsed["outcomes"][0]["plan_id"] == "A|1|2"
    assert parsed["outcomes"][0]["status"] == "3"
    assert parsed["setups"][0] == {"event_type": "A_CREATED", "entity_id": "A|1|2", "decision_time": 1000}


def test_manifest_rejects_wrong_timeframe_and_insufficient_warmup(tmp_path: Path) -> None:
    with pytest.raises(GoldenDataError, match="timeframe"):
        replace(_manifest(tmp_path), timeframe="15m").validate()
    with pytest.raises(GoldenDataError, match="warm-up"):
        replace(_manifest(tmp_path), source_bars=100, warmup_bars=1, compared_bars=99).validate()


def test_manifest_distinguishes_pine_and_data_symbols_and_is_deterministic(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    manifest.validate()
    first = tmp_path / "one.json"
    second = tmp_path / "two.json"
    manifest.write(first)
    manifest.write(second)
    assert first.read_bytes() == second.read_bytes()
    assert json.loads(first.read_text(encoding="utf-8"))["data_symbol"] == "BTCUSDT"


def test_numeric_timestamps_are_normalized_to_milliseconds(tmp_path: Path) -> None:
    path = tmp_path / "epoch.csv"
    headers = ["Time"] + [f"P5D_SLOT_{index:02d}" for index in range(1, 13)]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerow(["1767225600"] + list(range(1, 13)))
    assert load_tradingview_page(path, "CORE")[0]["chart_time"] == 1_767_225_600_000


def test_price_is_tick_aware_but_ratio_tolerance_is_tight() -> None:
    pine = {1: {"last_15m_high": 100.0, "vr": 1.0}}
    python = {1: {"last_15m_high": 100.1, "vr": 1.0000000001}}
    report = _series_level_report("TEST", ("last_15m_high", "vr"), pine, python, 0.1)
    assert report["mismatch_count"] == 0
    python[1]["vr"] = 1.000001
    report = _series_level_report("TEST", ("entry", "vr"), pine, python, 0.1)
    assert report["first_mismatch"]["field"] == "vr"
    assert report["first_mismatch"]["tolerance"] == 1e-9


def test_wrong_pine_symbol_is_rejected(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    logs = {"meta": [{"symbol": "OTHER:BTC", "mintick": 0.1, "timeframe": "5", "config_fingerprint": CONFIG.fingerprint}]}
    with pytest.raises(GoldenDataError, match="wrong Pine symbol"):
        validate_log_metadata(manifest, logs)


def test_wrong_python_symbol_and_timeframe_are_rejected(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    output = tmp_path / "python"
    output.mkdir()
    base = {"timeframe": "5m", "config_fingerprint": CONFIG.fingerprint, "symbols": ["ETHUSDT"], "pine_symbol_ids": {"ETHUSDT": "BINANCE:ETHUSDT.P"}, "tick_sizes": {"ETHUSDT": 0.1}, "source_file_hashes": {"file": manifest.ohlcv_file_hash}}
    (output / "dataset_manifest.json").write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(GoldenDataError, match="symbol"):
        validate_python_run(manifest, output)
    base.update({"timeframe": "15m", "symbols": ["BTCUSDT"], "pine_symbol_ids": {"BTCUSDT": "BINANCE:BTCUSDT.P"}, "tick_sizes": {"BTCUSDT": 0.1}})
    (output / "dataset_manifest.json").write_text(json.dumps(base), encoding="utf-8")
    with pytest.raises(GoldenDataError, match="timeframe"):
        validate_python_run(manifest, output)


def test_duplicate_identical_log_records_deduplicate_and_conflicts_fail(tmp_path: Path) -> None:
    path = tmp_path / "pine.log"
    first = "P5D_OUTCOME|1|A~1|1|10|1000|2"
    path.write_text(first + "\n" + first + "\n", encoding="utf-8")
    assert len(parse_pine_log(path)["outcomes"]) == 1
    path.write_text(first + "\nP5D_OUTCOME|1|A~1|2|10|1000|2\n", encoding="utf-8")
    with pytest.raises(GoldenDataError, match="conflicting duplicate"):
        parse_pine_log(path)


def test_first_mismatch_is_classified_and_contains_context() -> None:
    report = _series_level_report("TEST", ("s15_publication_time",), {1: {"s15_publication_time": 10}}, {1: {"s15_publication_time": 11}}, 0.1)
    mismatch = report["first_mismatch"]
    assert mismatch["category"] == "HTF_PUBLICATION_MISMATCH"
    assert mismatch["timestamp"] == 1
    assert mismatch["nearby_context"] == {"previous": 1 - 300_000, "next": 1 + 300_000}


def test_missing_real_evidence_returns_incomplete(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    path = tmp_path / "fixture_manifest.json"
    manifest.write(path)
    report = compare_real_fixture(path, tmp_path / "python")
    assert report["status"] == ParityStatus.REAL_PINE_PARITY_INCOMPLETE.value
    assert report["reason"]


def test_file_hash_changes_with_evidence(tmp_path: Path) -> None:
    path = tmp_path / "evidence.csv"
    path.write_text("one\n", encoding="utf-8")
    first = file_sha256(path)
    path.write_text("two\n", encoding="utf-8")
    assert file_sha256(path) != first


def test_complete_fixture_normalizes_without_manual_row_editing(tmp_path: Path) -> None:
    hashes: dict[str, str] = {}
    for page in PAGES:
        path = tmp_path / f"{page.lower()}.csv"
        _write_page(path, precision=float(int((BASE + timedelta(minutes=5 * MIN_WARMUP_BARS)).timestamp() * 1000)) if page == "CORE" else 1.0)
        hashes[page] = file_sha256(path)
    ohlcv = tmp_path / "ohlcv.csv"
    ohlcv.write_text("fixture\n", encoding="utf-8")
    log = tmp_path / "pine.log"
    log.write_text(f"P5D_META|BINANCE:BTCUSDT.P|0.1|5|0|{CONFIG.fingerprint}\n", encoding="utf-8")
    manifest = replace(_manifest(tmp_path), tradingview_export_hashes=hashes, ohlcv_file_hash=file_sha256(ohlcv), pine_log_hash=file_sha256(log))
    manifest_path = tmp_path / "fixture_manifest.json"
    manifest.write(manifest_path)
    result = export_normalized_golden(manifest_path, tmp_path / "normalized")
    assert len(result["series"]) == 1
    assert (tmp_path / "normalized" / "pine_golden_series.csv").exists()


def test_tradingview_core_ohlcv_normalization_preserves_unrounded_values(tmp_path: Path) -> None:
    source = tmp_path / "core.csv"
    headers = ["Time", "open", "high", "low", "close", "volume"] + [f"P5D_SLOT_{index:02d}" for index in range(1, 13)]
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(headers)
        writer.writerow(["2026-01-01T00:00:00Z", "100.123456789", "101", "99", "100.987654321", "12.5"] + list(range(1, 13)))
    output = tmp_path / "ohlcv.csv"
    export_canonical_ohlcv_from_tradingview(source, output, "BTCUSDT")
    with output.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["open"] == "100.123456789"
    assert rows[0]["close"] == "100.987654321"
    assert rows[0]["timestamp_close"] == "2026-01-01T00:05:00Z"
    assert rows[0]["symbol"] == "BTCUSDT" and rows[0]["timeframe"] == "5m"
