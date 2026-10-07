from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, urlparse

import pytest

from research.scalper.config import load_frozen_config
from research.scalper.golden import GoldenDataError
from research.scalper.log_bridge import (
    BAR_MS, PARAM_KEYS, RECORD_FIELDS, canonical_rows, feed_equivalence,
    fetch_binance_usdm_5m, map_binance_perpetual, parse_bounded_log,
    normalize_tradingview_log, required_ohlcv_range, validate_frozen_params,
    write_canonical_csv,
)


FIRST = 1_780_000_100_000  # aligned 5m close
CONFIG = load_frozen_config()


def _synthetic_log(path: Path, *, bars: int = 2, drop: str | None = None, duplicate: str | None = None, end: bool = True) -> None:
    first = FIRST - FIRST % BAR_MS
    start = first
    finish = first + (bars - 1) * BAR_MS
    lines = [f"2026 Pine: P5D_BEGIN|1.3.0|BINANCE:BTCUSDT.P|0.1|5|{CONFIG.fingerprint}|{start}|{finish}|1000|{first}"]
    lines.append("P5D_PARAMS|" + "|".join(str(getattr(CONFIG, key)) for key in PARAM_KEYS))
    for sequence in range(1, bars + 1):
        stamp = first + (sequence - 1) * BAR_MS
        for kind, fields in RECORD_FIELDS.items():
            if kind == drop and sequence == 1:
                continue
            values = {field: "0" for field in fields}
            values.update(sequence=str(sequence), time_close=str(stamp))
            if kind == "P5D_CORE":
                values.update(bar_index=str(999 + sequence), open="100", high="101", low="99", close="100.5", volume="10")
            line = kind + "|" + "|".join(values[field] for field in fields)
            lines.append(line)
            if kind == duplicate and sequence == 1:
                lines.append(line)
    if end:
        lines.append(f"P5D_END|1.3.0|{bars}|0|{finish + BAR_MS}|{finish}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_ticker_mapping_is_explicit() -> None:
    assert map_binance_perpetual("BINANCE:BTCUSDT.P") == "BTCUSDT"
    with pytest.raises(GoldenDataError, match="unsupported"):
        map_binance_perpetual("BYBIT:BTCUSDT.P")


def test_machine_schema_matches_log_parser() -> None:
    schema = json.loads(Path("docs/schemas/pro_scalper_pine_log_golden_v1.json").read_text(encoding="utf-8"))
    assert schema["schema_version"] == "1.3.0"
    assert schema["maximum_snapshot_bars"] == 200
    for kind, fields in RECORD_FIELDS.items():
        assert tuple(schema["records"][kind]) == fields
    assert tuple(schema["records"]["P5D_PARAMS"]) == PARAM_KEYS


def test_tradingview_csv_wrapper_and_grouped_numbers_normalize_losslessly(tmp_path: Path) -> None:
    plain = tmp_path / "plain.log"
    wrapped = tmp_path / "tradingview.csv"
    normalized = tmp_path / "normalized.log"
    _synthetic_log(plain)
    original_lines = plain.read_text(encoding="utf-8").splitlines()
    original_lines.append(f"P5D_SETUP|A_CREATED|A~BTC~5~1,234|{FIRST - FIRST % BAR_MS}")
    with wrapped.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(("Tarih", "Mesaj"))
        for line in original_lines:
            writer.writerow(("2026-10-06T00:00:00+03:00", line.replace(str(FIRST - FIRST % BAR_MS), f"{FIRST - FIRST % BAR_MS:,}")))
    metadata = normalize_tradingview_log(wrapped, normalized)
    assert metadata["records"] == len(original_lines)
    assert metadata["csv_wrapped"] is True
    assert metadata["original_sha256"] != metadata["normalized_sha256"]
    assert len(parse_bounded_log(normalized)["series"]) == 2
    assert "A~BTC~5~1,234" in normalized.read_text(encoding="utf-8")


def test_log_begin_end_sequences_and_exact_bar_context(tmp_path: Path) -> None:
    path = tmp_path / "pine.log"
    _synthetic_log(path)
    parsed = parse_bounded_log(path)
    assert len(parsed["series"]) == 2
    assert parsed["series"][0]["close"] == 100.5
    assert parsed["series"][0]["active_new_15m_publish"] == parsed["series"][0]["new_15m_publish"]
    assert parsed["series"][0]["active_directional_state"] == parsed["series"][0]["directional_state"]
    assert parsed["series"][0]["active_regime_epoch"] == parsed["series"][0]["regime_epoch"]
    assert parsed["begin"]["mintick"] == 0.1
    validate_frozen_params(parsed, CONFIG)
    first_open, last_open = required_ohlcv_range(parsed)
    assert first_open == parsed["series"][0]["time_close"] - 1001 * BAR_MS
    assert last_open == parsed["series"][-1]["time_close"] + 47 * BAR_MS


@pytest.mark.parametrize("change,reason", [(dict(end=False), "truncated"), (dict(drop="P5D_STATE"), "missing snapshot"), (dict(duplicate="P5D_CORE"), "duplicate")])
def test_log_truncation_and_duplicate_never_pass(tmp_path: Path, change: dict, reason: str) -> None:
    path = tmp_path / "pine.log"
    _synthetic_log(path, **change)
    with pytest.raises(GoldenDataError, match=reason):
        parse_bounded_log(path)


def test_log_rejects_wrong_config_and_short_loaded_history(tmp_path: Path) -> None:
    path = tmp_path / "pine.log"
    _synthetic_log(path)
    content = path.read_text(encoding="utf-8")
    path.write_text(content.replace("|1000|", "|2|", 1), encoding="utf-8")
    with pytest.raises(GoldenDataError, match="750"):
        parse_bounded_log(path)


def test_old_five_record_log_is_rejected_as_incompatible(tmp_path: Path) -> None:
    path = tmp_path / "pine.log"
    _synthetic_log(path)
    path.write_text(path.read_text(encoding="utf-8").replace("P5D_BEGIN|1.3.0", "P5D_BEGIN|1.2.0"), encoding="utf-8")
    with pytest.raises(GoldenDataError, match="wrong Pine Log schema"):
        parse_bounded_log(path)


def test_changed_pine_input_is_rejected_even_with_matching_static_fingerprint(tmp_path: Path) -> None:
    path = tmp_path / "pine.log"
    _synthetic_log(path)
    text = path.read_text(encoding="utf-8")
    text = text.replace("P5D_PARAMS|14|", "P5D_PARAMS|15|", 1)
    path.write_text(text, encoding="utf-8")
    with pytest.raises(GoldenDataError, match="atr_fast_length"):
        validate_frozen_params(parse_bounded_log(path), CONFIG)


def test_feed_equivalence_checks_every_bar_and_volume(tmp_path: Path) -> None:
    path = tmp_path / "pine.log"
    _synthetic_log(path)
    parsed = parse_bounded_log(path)
    candles = [{"timestamp_close": row["time_close"], "open": 100, "high": 101, "low": 99, "close": 100.5, "volume": 10} for row in parsed["series"]]
    assert feed_equivalence(parsed, candles)["status"] == "FEED_EQUIVALENT"
    candles[1]["close"] = 100.6
    assert feed_equivalence(parsed, candles)["field"] == "close"
    candles[1]["close"] = 100.5
    candles[0]["volume"] = 10.01
    assert feed_equivalence(parsed, candles)["field"] == "volume"


def test_binance_provider_paginates_and_reuses_hash_bound_cache(tmp_path: Path) -> None:
    first = FIRST - FIRST % BAR_MS
    last = first + 1000 * BAR_MS
    calls: list[str] = []

    def read(url: str) -> bytes:
        calls.append(url)
        query = parse_qs(urlparse(url).query)
        begin = int(query["startTime"][0])
        limit = int(query["limit"][0])
        return json.dumps([[stamp, "100", "101", "99", "100", "10", stamp + BAR_MS - 1] for stamp in range(begin, min(last + BAR_MS, begin + limit * BAR_MS), BAR_MS)]).encode()

    rows, meta = fetch_binance_usdm_5m("BTCUSDT", first, last, tmp_path, reader=read, pause=lambda _seconds: None)
    assert len(rows) == 1001 and len(calls) == 2 and meta["source"] == "NETWORK"
    again, cached = fetch_binance_usdm_5m("BTCUSDT", first, last, tmp_path, reader=lambda _url: pytest.fail("cache missed"))
    assert again == rows and cached["sha256"] == meta["sha256"] and cached["source"] == "CACHE"
    assert canonical_rows(rows, "BTCUSDT")[0]["timestamp_close"] == first + BAR_MS


def test_provider_rejects_missing_bar_instead_of_repairing(tmp_path: Path) -> None:
    first = FIRST - FIRST % BAR_MS
    def missing(_url: str) -> bytes:
        return json.dumps([[first, "100", "101", "99", "100", "10", first + BAR_MS - 1], [first + 2 * BAR_MS, "100", "101", "99", "100", "10", first + 3 * BAR_MS - 1]]).encode()
    with pytest.raises(GoldenDataError, match="missing"):
        fetch_binance_usdm_5m("BTCUSDT", first, first + 2 * BAR_MS, tmp_path, reader=missing)


def test_one_command_orchestrator_refuses_false_pass_without_plan(tmp_path: Path) -> None:
    from scripts.build_and_compare_pine_log_golden import run

    input_dir = tmp_path / "input"
    input_dir.mkdir()
    _synthetic_log(input_dir / "pine.log")
    parsed = parse_bounded_log(input_dir / "pine.log")
    first, last = required_ohlcv_range(parsed)
    checkpoint_by_close = {row["time_close"]: row for row in parsed["series"]}
    rows = []
    for opened in range(first, last + BAR_MS, BAR_MS):
        observed = checkpoint_by_close.get(opened + BAR_MS)
        rows.append({"timestamp_open": opened, "timestamp_close": opened + BAR_MS, "open": 100, "high": 101, "low": 99, "close": observed["close"] if observed else 100, "volume": 10, "symbol": "BTCUSDT", "timeframe": "5m"})
    local_file = tmp_path / "local.csv"
    write_canonical_csv(local_file, rows)
    result = run(input_dir, tmp_path / "output", local_ohlcv=local_file)
    assert result["status"] != "REAL_PINE_PARITY_PASS"
    assert result["first_causal_divergence"] is not None
    assert result["feed"]["status"] == "FEED_EQUIVALENT"
    assert (tmp_path / "output" / "fixture_manifest.json").exists()


def test_pine_log_surface_is_read_only_and_bounded() -> None:
    source = Path("tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine").read_text(encoding="utf-8")
    assert 'input.string("OFF", "Parity Export Mode"' in source
    assert "int P5D_LOG_MAX_BARS = 200" in source
    assert source.count("P5D_BEGIN|") == 1 and source.count("P5D_END|") == 1
    assert all(source.count(f'"{kind}|') == 1 for kind in RECORD_FIELDS)
    assert source.count("P5D_SLOT_") == 0
    assert source.count("P5D_ACTIVE|") == 0
    assert source.count("request.security(") == 2
    assert source.count("alertcondition(") == 11
    trading = source[source.index("// C. Pure mathematical primitives"):source.index("// Phase 5 research accounting")]
    assert "parityLogBar" not in trading and "p5dLoggedBars" not in trading
    market = source.split("f_emitParityMarket(int sequence) =>", 1)[1].split("f_emitParityDecision", 1)[0]
    decision = source.split("f_emitParityDecision(int sequence) =>", 1)[1].split("if parityLogBar", 1)[0]
    assert len(set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", market))) <= 70
    assert len(set(re.findall(r"[A-Za-z_][A-Za-z0-9_]*", decision))) <= 70
    assert "table.cell(" not in market + decision and "request.security(" not in market + decision


def test_log_snapshot_format_placeholder_counts_match_arguments() -> None:
    source = Path("tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine").read_text(encoding="utf-8")
    lines = [line.strip() for line in source.splitlines() if line.strip().startswith('log.info("P5D_')]
    for line in lines:
        quoted = re.match(r'log\.info\("([^"]*)"', line)
        assert quoted is not None
        placeholders = {int(index) for index in re.findall(r"\{(\d+)\}", quoted.group(1))}
        arguments = line[quoted.end():].lstrip(", ").removesuffix(")")
        depth = 0
        in_string = False
        count = 1 if arguments else 0
        for character in arguments:
            if character == '"':
                in_string = not in_string
            elif not in_string and character == "(":
                depth += 1
            elif not in_string and character == ")":
                depth -= 1
            elif not in_string and depth == 0 and character == ",":
                count += 1
        assert placeholders == set(range(count)), line[:90]


def test_runtime_heartbeat_is_independent_and_gate_reads_authoritative_values() -> None:
    source = Path("tools/tradingview/PROFESSIONAL_SCALPER_RESEARCH_MVP_V0_1.pine").read_text(encoding="utf-8")
    diagnostic = source.split("// Phase 5D.4 observation only.", 1)[1]
    heartbeat = next(line for line in diagnostic.splitlines() if '"P5D_HEARTBEAT|' in line)
    gate = next(line for line in diagnostic.splitlines() if '"P5D_GATE|' in line)
    assert source.count('"P5D_HEARTBEAT|') == 1
    assert source.count('"P5D_GATE|') == 1
    assert "if barstate.islastconfirmedhistory\n    log.warning(\"P5D_HEARTBEAT|" in diagnostic
    assert all(name not in heartbeat for name in ("parityExportPage", "parityLogBar", "supportedTimeframe", "debugMode", "parityWindowStart", "parityWindowEnd"))
    assert all(name in gate for name in ("parityExportPage", "supportedTimeframe", "barstate.isconfirmed", "time_close", "parityWindowStart", "parityWindowEnd", "parityLogBar", "p5dWindowConfirmedBars", "p5dLoggedBars", "p5dLogEnded", "p5dLogOverflow"))
    assert source.count("request.security(") == 2
    assert source.count("alertcondition(") == 11
    assert "parityLogBar" not in source[source.index("// C. Pure mathematical primitives"):source.index("// Phase 5 research accounting")]
