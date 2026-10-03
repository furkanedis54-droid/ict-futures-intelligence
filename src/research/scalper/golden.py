from __future__ import annotations

import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Iterable

from .config import ScalperResearchConfig
from .data import parse_utc
from .models import ParityStatus


SCHEMA_VERSION = "1.1.0"
MIN_WARMUP_BARS = 750
PAGES: dict[str, tuple[str, ...]] = {
    "CORE": ("time_close", "atr_fast", "atr_slow", "previous_atr", "vr", "s15_de", "long_db", "short_db", "rvol", "micro_upper", "micro_lower", "shock"),
    "STRUCTURE": ("new_15m_publish", "s15_publication_time", "pivot_high_accepted", "last_15m_high_id", "last_15m_high", "last_15m_high_class", "pivot_low_accepted", "last_15m_low_id", "last_15m_low", "last_15m_low_class", "bull_bos", "bear_bos"),
    "ACTIVE": ("active_new_15m_publish", "active_s15_publication_time", "s15_close", "nearest_active_high", "nearest_active_high_id", "nearest_active_low", "nearest_active_low_id", "active_high_count", "active_low_count", "state_transition", "active_directional_state", "active_regime_epoch"),
    "STATE": ("latest_bull_bos_id", "latest_bear_bos_id", "pending_bos_id", "directional_state", "regime_epoch", "accepted_high_count", "accepted_low_count", "range_persistence_count", "volatility_state", "new_1h_publish", "s1h_publication_time", "context"),
    "SETUP_A": ("a_created", "a_pullback", "a_armed", "a_trigger", "a_candidate", "a_selected", "a_terminal", "a_state", "a_direction", "a_target_id", "a_creation_bar", "a_armed_bar"),
    "SETUP_B": ("b_range_frozen", "b_breakout_qualified", "b_armed", "b_retest", "b_confirm", "b_candidate", "b_selected", "b_terminal", "b_state", "b_direction", "b_target_id", "b_range_creation_bar"),
}

ENUM_MAPPINGS = {
    "directional_state": {"UNCERTAIN": 0, "UP": 1, "DOWN": -1, "RANGE": 2, "PENDING_UP": 3, "PENDING_DOWN": -3},
    "volatility_state": {"UNAVAILABLE": 0, "COMPRESSED": 1, "NORMAL": 2, "EXPANDING": 3, "EXTREME": 4},
    "setup_state": {"IDLE": 0, "WATCH": 1, "ARMED": 2, "PLAN": 3, "TERMINAL": 4},
    "direction": {"SHORT": -1, "NONE": 0, "LONG": 1},
    "quality": {"VALID": 1, "STRONG": 2},
    "outcome": {"PENDING": 0, "TARGET": 1, "STOP": 2, "AMBIGUOUS": 3, "EXPIRED": 4},
}

LEVEL_FIELDS = {
    "LEVEL_1_PRIMITIVES": PAGES["CORE"][1:],
    "LEVEL_2_HTF_STRUCTURE": PAGES["STRUCTURE"] + PAGES["ACTIVE"],
    "LEVEL_3_STATE": PAGES["STATE"],
    "LEVEL_4_SETUPS": PAGES["SETUP_A"] + PAGES["SETUP_B"],
}

MISMATCH_CATEGORIES = {
    "atr_fast": "RMA_INITIALIZATION_MISMATCH",
    "atr_slow": "RMA_INITIALIZATION_MISMATCH",
    "previous_atr": "RMA_INITIALIZATION_MISMATCH",
    "s15_publication_time": "HTF_PUBLICATION_MISMATCH",
    "s1h_publication_time": "HTF_PUBLICATION_MISMATCH",
    "pivot_high_accepted": "PIVOT_AVAILABILITY_MISMATCH",
    "pivot_low_accepted": "PIVOT_AVAILABILITY_MISMATCH",
    "bull_bos": "BOS_LIFECYCLE_MISMATCH",
    "bear_bos": "BOS_LIFECYCLE_MISMATCH",
    "active_new_15m_publish": "HTF_PUBLICATION_MISMATCH",
    "active_s15_publication_time": "HTF_PUBLICATION_MISMATCH",
    "s15_close": "DATA_FEED_MISMATCH",
    "nearest_active_high": "BOS_LIFECYCLE_MISMATCH",
    "nearest_active_high_id": "BOS_LIFECYCLE_MISMATCH",
    "nearest_active_low": "BOS_LIFECYCLE_MISMATCH",
    "nearest_active_low_id": "BOS_LIFECYCLE_MISMATCH",
    "active_high_count": "BOS_LIFECYCLE_MISMATCH",
    "active_low_count": "BOS_LIFECYCLE_MISMATCH",
    "state_transition": "STATE_MACHINE_MISMATCH",
    "active_directional_state": "STATE_MACHINE_MISMATCH",
    "active_regime_epoch": "STATE_MACHINE_MISMATCH",
    "directional_state": "STATE_MACHINE_MISMATCH",
    "regime_epoch": "STATE_MACHINE_MISMATCH",
}


class GoldenDataError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class GoldenFixtureManifest:
    fixture_name: str
    pine_symbol_id: str
    data_symbol: str
    market_type: str
    timeframe: str
    mintick: float
    config_fingerprint: str
    pine_source_commit: str
    python_engine_commit: str
    data_start: str
    comparison_start: str
    comparison_end: str
    source_bars: int
    warmup_bars: int
    compared_bars: int
    tradingview_export_hashes: dict[str, str]
    ohlcv_file: str
    ohlcv_file_hash: str
    page_files: dict[str, str]
    log_file: str
    pine_log_hash: str
    export_schema_version: str = SCHEMA_VERSION

    @classmethod
    def from_path(cls, path: Path) -> "GoldenFixtureManifest":
        raw = json.loads(path.read_text(encoding="utf-8"))
        manifest = cls(**raw)
        manifest.validate()
        return manifest

    def validate(self) -> None:
        if self.timeframe != "5m":
            raise GoldenDataError("golden fixture timeframe must be 5m")
        if not self.pine_symbol_id or not self.data_symbol:
            raise GoldenDataError("Pine symbol ID and canonical data symbol are required")
        if self.mintick <= 0:
            raise GoldenDataError("golden fixture mintick must be positive")
        if self.export_schema_version != SCHEMA_VERSION:
            raise GoldenDataError(f"unsupported golden schema {self.export_schema_version}")
        missing = sorted(set(PAGES) - set(self.page_files))
        if missing:
            raise GoldenDataError(f"missing parity pages: {missing}")
        if parse_utc(self.data_start) >= parse_utc(self.comparison_start):
            raise GoldenDataError("DATA_START must precede COMPARISON_START for warm-up")
        if parse_utc(self.comparison_start) >= parse_utc(self.comparison_end):
            raise GoldenDataError("comparison interval is invalid")
        if self.warmup_bars < MIN_WARMUP_BARS:
            raise GoldenDataError(f"fixture requires at least {MIN_WARMUP_BARS} warm-up bars")
        if self.compared_bars <= 0 or self.source_bars < self.warmup_bars + self.compared_bars:
            raise GoldenDataError("fixture bar counts are inconsistent")

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), sort_keys=True, indent=2) + "\n", encoding="utf-8")


def file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _slot_column(fieldnames: Iterable[str], slot: int) -> str:
    token = f"P5D_SLOT_{slot:02d}"
    matches = [name for name in fieldnames if token in name]
    if len(matches) != 1:
        raise GoldenDataError(f"expected one {token} column, found {matches}")
    return matches[0]


def _time_column(fieldnames: Iterable[str]) -> str:
    candidates = [name for name in fieldnames if name.strip().lower() in {"time", "timestamp", "datetime", "date"}]
    if len(candidates) != 1:
        raise GoldenDataError(f"expected one TradingView time column, found {candidates}")
    return candidates[0]


def _timestamp_ms(raw: str) -> int:
    value = raw.strip()
    if not value:
        raise GoldenDataError("blank timestamp")
    if value.replace(".", "", 1).isdigit():
        numeric = float(value)
        return int(numeric if numeric > 10_000_000_000 else numeric * 1000)
    return int(parse_utc(value).timestamp() * 1000)


def _number(raw: str) -> float | None:
    stripped = raw.strip()
    if stripped == "" or stripped.lower() in {"na", "nan"}:
        return None
    return float(stripped)


def load_tradingview_page(path: Path, page: str) -> list[dict[str, Any]]:
    if page not in PAGES:
        raise GoldenDataError(f"unknown parity page {page}")
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise GoldenDataError(f"{path}: missing CSV header")
        time_column = _time_column(reader.fieldnames)
        slots = [_slot_column(reader.fieldnames, index) for index in range(1, 13)]
        rows: list[dict[str, Any]] = []
        seen: set[int] = set()
        for source in reader:
            chart_time = _timestamp_ms(source[time_column])
            if chart_time in seen:
                raise GoldenDataError(f"{path}: duplicate timestamp {chart_time}")
            seen.add(chart_time)
            row: dict[str, Any] = {"chart_time": chart_time}
            for field, column in zip(PAGES[page], slots, strict=True):
                row[field] = _number(source[column])
            rows.append(row)
    return rows


def export_canonical_ohlcv_from_tradingview(path: Path, output: Path, symbol: str) -> None:
    """Normalize the chart's own 5m OHLCV columns; never substitute another feed."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise GoldenDataError(f"{path}: missing CSV header")
        time_column = _time_column(reader.fieldnames)
        normalized = {name.strip().lower(): name for name in reader.fieldnames}
        required = {name: normalized.get(name) for name in ("open", "high", "low", "close", "volume")}
        missing = [name for name, column in required.items() if column is None]
        if missing:
            raise GoldenDataError(f"TradingView CORE export lacks canonical OHLCV columns: {missing}")
        rows = []
        for source in reader:
            opened_ms = _timestamp_ms(source[time_column])
            opened = datetime.fromtimestamp(opened_ms / 1000, tz=timezone.utc)
            closed = opened + timedelta(minutes=5)
            rows.append({"timestamp_open": opened.isoformat().replace("+00:00", "Z"), "timestamp_close": closed.isoformat().replace("+00:00", "Z"), "open": source[required["open"]], "high": source[required["high"]], "low": source[required["low"]], "close": source[required["close"]], "volume": source[required["volume"]], "symbol": symbol, "timeframe": "5m"})
    _write_rows(output, rows)


def merge_parity_pages(manifest_path: Path) -> tuple[GoldenFixtureManifest, list[dict[str, Any]]]:
    manifest = GoldenFixtureManifest.from_path(manifest_path)
    if manifest.config_fingerprint != ScalperResearchConfig.from_mapping(json.loads((Path(__file__).resolve().parents[3] / "configs" / "pro_scalper_phase5c_v1.json").read_text(encoding="utf-8"))).fingerprint:
        raise GoldenDataError("fixture config fingerprint differs from frozen contract")
    root = manifest_path.parent
    if file_sha256(root / manifest.ohlcv_file) != manifest.ohlcv_file_hash:
        raise GoldenDataError("canonical OHLCV hash mismatch")
    if file_sha256(root / manifest.log_file) != manifest.pine_log_hash:
        raise GoldenDataError("Pine log hash mismatch")
    merged: dict[int, dict[str, Any]] = {}
    reference_times: set[int] | None = None
    for page in PAGES:
        path = root / manifest.page_files[page]
        expected_hash = manifest.tradingview_export_hashes.get(page)
        if expected_hash and file_sha256(path) != expected_hash:
            raise GoldenDataError(f"{page} export hash mismatch")
        rows = load_tradingview_page(path, page)
        times = {row["chart_time"] for row in rows}
        if reference_times is None:
            reference_times = times
        elif times != reference_times:
            raise GoldenDataError(f"{page} timestamps differ from CORE")
        for row in rows:
            merged.setdefault(row["chart_time"], {}).update(row)
    return manifest, [merged[key] for key in sorted(merged)]


def parse_pine_log(path: Path) -> dict[str, list[dict[str, Any]]]:
    output: dict[str, list[dict[str, Any]]] = {"meta": [], "setups": [], "plans": [], "outcomes": [], "terminals": []}
    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        start = raw_line.find("P5D_")
        if start < 0:
            continue
        parts = raw_line[start:].strip().split("|")
        kind = parts[0]
        if kind == "P5D_META" and len(parts) == 6:
            output["meta"].append({"symbol": parts[1], "mintick": float(parts[2]), "timeframe": parts[3], "first_time": int(parts[4]), "config_fingerprint": parts[5]})
        elif kind == "P5D_PLAN" and len(parts) == 27:
            names = ("sequence", "plan_id", "setup", "direction", "quality", "plan_bar", "plan_time", "entry", "stop", "target", "target_id", "gross_reward", "gross_risk", "net_reward", "net_risk", "net_rr", "momentum_vote", "participation_vote", "context_vote", "directional_state", "volatility_state", "regime_epoch", "creation_bar", "creation_time", "armed_bar", "armed_time")
            row = dict(zip(names, parts[1:], strict=True))
            row["plan_id"] = row["plan_id"].replace("~", "|")
            output["plans"].append(row)
        elif kind == "P5D_OUTCOME" and len(parts) == 7:
            row = dict(zip(("sequence", "plan_id", "status", "outcome_bar", "outcome_time", "bars_to_outcome"), parts[1:], strict=True))
            row["plan_id"] = row["plan_id"].replace("~", "|")
            output["outcomes"].append(row)
        elif kind == "P5D_TERMINAL" and len(parts) == 6:
            output["terminals"].append({"setup": parts[1], "entity_id": parts[2].replace("~", "|"), "terminal": parts[3], "reason": parts[4], "time": parts[5]})
        elif kind == "P5D_SETUP" and len(parts) == 4:
            output["setups"].append({"event_type": parts[1], "entity_id": parts[2].replace("~", "|"), "decision_time": int(parts[3])})
    for key, identity_fields in (("setups", ("event_type", "entity_id", "decision_time")), ("plans", ("plan_id",)), ("outcomes", ("plan_id",)), ("terminals", ("setup", "entity_id", "time"))):
        unique: dict[tuple[Any, ...], dict[str, Any]] = {}
        for row in output[key]:
            identity = tuple(row[field] for field in identity_fields)
            if identity in unique and unique[identity] != row:
                raise GoldenDataError(f"conflicting duplicate {key} record {identity}")
            unique[identity] = row
        output[key] = list(unique.values())
    return output


def validate_log_metadata(manifest: GoldenFixtureManifest, logs: dict[str, list[dict[str, Any]]]) -> None:
    if not logs["meta"]:
        raise GoldenDataError("P5D_META is missing from Pine log")
    for row in logs["meta"]:
        if row["symbol"] != manifest.pine_symbol_id:
            raise GoldenDataError(f"wrong Pine symbol: {row['symbol']}")
        if row["timeframe"] != "5":
            raise GoldenDataError(f"wrong Pine timeframe: {row['timeframe']}")
        if abs(row["mintick"] - manifest.mintick) > 1e-12:
            raise GoldenDataError("Pine mintick differs from fixture manifest")
        if row["config_fingerprint"] != manifest.config_fingerprint:
            raise GoldenDataError("Pine config fingerprint differs from fixture manifest")


def validate_python_run(manifest: GoldenFixtureManifest, output: Path) -> None:
    run_manifest = json.loads((output / "dataset_manifest.json").read_text(encoding="utf-8"))
    if run_manifest.get("timeframe") != "5m":
        raise GoldenDataError("Python run timeframe must be 5m")
    if run_manifest.get("config_fingerprint") != manifest.config_fingerprint:
        raise GoldenDataError("Python run config fingerprint differs from fixture")
    if run_manifest.get("symbols") != [manifest.data_symbol]:
        raise GoldenDataError("Python run symbol differs from canonical fixture symbol")
    if run_manifest.get("pine_symbol_ids", {}).get(manifest.data_symbol) != manifest.pine_symbol_id:
        raise GoldenDataError("Python run Pine symbol mapping differs from fixture")
    tick = run_manifest.get("tick_sizes", {}).get(manifest.data_symbol)
    if tick is None or abs(float(tick) - manifest.mintick) > 1e-12:
        raise GoldenDataError("Python run tick size differs from fixture")
    if manifest.ohlcv_file_hash not in set(run_manifest.get("source_file_hashes", {}).values()):
        raise GoldenDataError("Python run did not consume the fixture OHLCV file")


def export_normalized_golden(manifest_path: Path, output: Path) -> dict[str, Any]:
    manifest, series = merge_parity_pages(manifest_path)
    logs = parse_pine_log(manifest_path.parent / manifest.log_file)
    validate_log_metadata(manifest, logs)
    output.mkdir(parents=True, exist_ok=True)
    _write_rows(output / "pine_golden_series.csv", series)
    _write_rows(output / "pine_golden_setups.csv", logs["setups"])
    _write_rows(output / "pine_golden_plans.csv", logs["plans"])
    _write_rows(output / "pine_golden_outcomes.csv", logs["outcomes"])
    _write_rows(output / "pine_golden_terminals.csv", logs["terminals"])
    return {"manifest": manifest, "series": series, **logs}


def _write_rows(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = list(rows[0]) if rows else ["empty"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def _iso_ms(value: str) -> int:
    return int(parse_utc(value).timestamp() * 1000)


def _python_expected_series(output: Path) -> list[dict[str, Any]]:
    series = _read_csv(output / "series.csv")
    events = _read_csv(output / "events.csv")
    events_by_time: dict[int, set[str]] = {}
    for event in events:
        events_by_time.setdefault(_iso_ms(event["decision_time"]), set()).add(event["event_type"])
    expected: list[dict[str, Any]] = []
    for source in series:
        decision_ms = _iso_ms(source["time_close"])
        event_types = events_by_time.get(decision_ms, set())
        state_name = source["directional_state"]
        volatility_name = source["volatility_state"]
        context_name = source["context"]
        a_state_name = source["setup_a_state"]
        b_state_name = source["setup_b_state"]
        row: dict[str, Any] = {
            "chart_time": decision_ms - 300_000,
            "time_close": decision_ms,
            "atr_fast": _number(source["atr_fast"]),
            "atr_slow": _number(source["atr_slow"]),
            "previous_atr": _number(source["previous_atr"]),
            "vr": _number(source["vr"]),
            "s15_de": _number(source["s15_de"]),
            "long_db": _number(source["long_db"]),
            "short_db": _number(source["short_db"]),
            "rvol": _number(source["rvol"]),
            "micro_upper": _number(source["micro_upper"]),
            "micro_lower": _number(source["micro_lower"]),
            "shock": 1.0 if source["shock"] == "True" else 0.0,
            "new_15m_publish": float("15M_PUBLISH" in event_types),
            "s15_publication_time": _iso_ms(source["s15_publication_time"]) if source["s15_publication_time"] else None,
            "pivot_high_accepted": float("PIVOT_HIGH_ACCEPTED" in event_types),
            "last_15m_high_id": _number(source["last_15m_high_id"]),
            "last_15m_high": _number(source["last_15m_high"]),
            "last_15m_high_class": _number(source["last_15m_high_class"]),
            "pivot_low_accepted": float("PIVOT_LOW_ACCEPTED" in event_types),
            "last_15m_low_id": _number(source["last_15m_low_id"]),
            "last_15m_low": _number(source["last_15m_low"]),
            "last_15m_low_class": _number(source["last_15m_low_class"]),
            "bull_bos": float("BULL_BOS" in event_types),
            "bear_bos": float("BEAR_BOS" in event_types),
            "active_new_15m_publish": float("15M_PUBLISH" in event_types),
            "active_s15_publication_time": _iso_ms(source["s15_publication_time"]) if source["s15_publication_time"] else None,
            "s15_close": _number(source["s15_close"]),
            "nearest_active_high": _number(source["nearest_active_high"]),
            "nearest_active_high_id": _number(source["nearest_active_high_id"]),
            "nearest_active_low": _number(source["nearest_active_low"]),
            "nearest_active_low_id": _number(source["nearest_active_low_id"]),
            "active_high_count": _number(source["active_high_count"]),
            "active_low_count": _number(source["active_low_count"]),
            "state_transition": float("STATE_CHANGE" in event_types),
            "active_directional_state": ENUM_MAPPINGS["directional_state"][state_name],
            "active_regime_epoch": _number(source["regime_epoch"]),
            "latest_bull_bos_id": _number(source["latest_bull_bos_id"]),
            "latest_bear_bos_id": _number(source["latest_bear_bos_id"]),
            "pending_bos_id": _number(source["pending_bos_id"]),
            "directional_state": ENUM_MAPPINGS["directional_state"][state_name],
            "regime_epoch": _number(source["regime_epoch"]),
            "accepted_high_count": _number(source["accepted_high_count"]),
            "accepted_low_count": _number(source["accepted_low_count"]),
            "range_persistence_count": _number(source["range_persistence_count"]),
            "volatility_state": ENUM_MAPPINGS["volatility_state"][volatility_name],
            "new_1h_publish": float("1H_PUBLISH" in event_types),
            "s1h_publication_time": _iso_ms(source["s1h_publication_time"]) if source["s1h_publication_time"] else None,
            "context": ENUM_MAPPINGS["direction"][context_name],
            "a_created": float("A_CREATED" in event_types),
            "a_pullback": float("A_PULLBACK" in event_types),
            "a_armed": float("A_ARMED" in event_types),
            "a_trigger": float("A_TRIGGER" in event_types),
            "a_candidate": float("A_PLAN_CANDIDATE" in event_types),
            "a_selected": float("A_SELECTED" in event_types),
            "a_terminal": float("A_TERMINAL" in event_types),
            "a_state": ENUM_MAPPINGS["setup_state"][a_state_name],
            "a_direction": _number(source["setup_a_direction"]),
            "a_target_id": _number(source["setup_a_target_id"]),
            "a_creation_bar": _number(source["setup_a_creation_bar"]),
            "a_armed_bar": _number(source["setup_a_armed_bar"]),
            "b_range_frozen": float("B_RANGE_FROZEN" in event_types),
            "b_breakout_qualified": float("B_BREAKOUT_QUALIFIED" in event_types),
            "b_armed": float("B_ARMED" in event_types),
            "b_retest": float("B_RETEST" in event_types),
            "b_confirm": float("B_CONFIRM" in event_types),
            "b_candidate": float("B_PLAN_CANDIDATE" in event_types),
            "b_selected": float("B_SELECTED" in event_types),
            "b_terminal": float("B_TERMINAL" in event_types),
            "b_state": ENUM_MAPPINGS["setup_state"][b_state_name],
            "b_direction": _number(source["setup_b_direction"]),
            "b_target_id": _number(source["setup_b_target_id"]),
            "b_range_creation_bar": _number(source["setup_b_range_creation_bar"]),
        }
        expected.append(row)
    return expected


def _equal_numeric(left: Any, right: Any, tolerance: float) -> tuple[bool, float | None]:
    if left is None or right is None:
        return left is None and right is None, None
    difference = abs(float(left) - float(right))
    return difference <= tolerance + 1e-12, difference


def _series_level_report(name: str, fields: tuple[str, ...], pine: dict[int, dict[str, Any]], python: dict[int, dict[str, Any]], mintick: float) -> dict[str, Any]:
    mismatches: list[dict[str, Any]] = []
    compared = 0
    price_fields = {"micro_upper", "micro_lower", "last_15m_high", "last_15m_low", "atr_fast", "atr_slow", "previous_atr", "s15_close", "nearest_active_high", "nearest_active_low"}
    ratio_fields = {"vr", "s15_de", "long_db", "short_db", "rvol"}
    for timestamp in sorted(pine.keys() | python.keys()):
        if timestamp not in pine or timestamp not in python:
            mismatches.append({"timestamp": timestamp, "field": "ROW", "pine_value": "PRESENT" if timestamp in pine else "MISSING", "python_value": "PRESENT" if timestamp in python else "MISSING", "absolute_difference": None, "tolerance": 0.0, "category": "BAR_ALIGNMENT_MISMATCH", "nearby_context": {"previous": timestamp - 300_000, "next": timestamp + 300_000}})
            continue
        for field in fields:
            compared += 1
            tolerance = mintick if field in price_fields else 1e-9 if field in ratio_fields else 0.0
            matches, difference = _equal_numeric(pine[timestamp].get(field), python[timestamp].get(field), tolerance)
            if not matches:
                mismatches.append({"timestamp": timestamp, "field": field, "pine_value": pine[timestamp].get(field), "python_value": python[timestamp].get(field), "absolute_difference": difference, "tolerance": tolerance, "category": MISMATCH_CATEGORIES.get(field, "SETUP_A_MISMATCH" if field.startswith("a_") else "SETUP_B_MISMATCH" if field.startswith("b_") else "UNKNOWN"), "nearby_context": {"previous": timestamp - 300_000, "next": timestamp + 300_000}})
    return {"level": name, "compared_observations": compared, "matches": compared - len(mismatches), "mismatch_count": len(mismatches), "first_mismatch": mismatches[0] if mismatches else None, "mismatches": mismatches}


def _plan_rows_from_logs(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    setup_names = {"1": "A", "2": "B"}
    quality_names = {"1": "VALID", "2": "STRONG"}
    directional_names = {str(value): name for name, value in ENUM_MAPPINGS["directional_state"].items()}
    volatility_names = {str(value): name for name, value in ENUM_MAPPINGS["volatility_state"].items()}
    normalized: list[dict[str, Any]] = []
    for row in rows:
        normalized.append({**row, "setup": setup_names[row["setup"]], "quality": quality_names[row["quality"]], "directional_state": directional_names[row["directional_state"]], "volatility_state": volatility_names[row["volatility_state"]], "plan_time": int(row["plan_time"])})
    return normalized


def _record_report(name: str, pine_rows: list[dict[str, Any]], python_rows: list[dict[str, str]], key: str, float_fields: set[str], mintick: float) -> dict[str, Any]:
    pine = {str(row[key]): row for row in pine_rows}
    python = {str(row[key]): row for row in python_rows if row.get("status") != "PENDING"}
    mismatches: list[dict[str, Any]] = []
    compared = 0
    for identity in sorted(pine.keys() | python.keys()):
        if identity not in pine or identity not in python:
            mismatches.append({"timestamp": None, "field": "ROW", "pine_value": "PRESENT" if identity in pine else "MISSING", "python_value": "PRESENT" if identity in python else "MISSING", "absolute_difference": None, "tolerance": 0.0, "category": "ID_RECONSTRUCTION_MISMATCH", "nearby_context": {"entity_id": identity}})
            continue
        common = (set(pine[identity]) & set(python[identity])) - {"sequence"}
        for field in sorted(common):
            compared += 1
            left, right = pine[identity][field], python[identity][field]
            if field in {"plan_time", "outcome_time", "creation_time", "armed_time"} and isinstance(right, str) and "T" in right:
                right = _iso_ms(right)
            tolerance = mintick if field in {"entry", "stop", "target", "gross_reward", "gross_risk", "net_reward", "net_risk"} else 1e-9 if field in float_fields else 0.0
            try:
                matches, difference = _equal_numeric(left, right, tolerance)
            except (TypeError, ValueError):
                matches, difference = str(left) == str(right), None
            if not matches:
                mismatches.append({"timestamp": None, "field": field, "pine_value": left, "python_value": right, "absolute_difference": difference, "tolerance": tolerance, "category": "COST_GEOMETRY_MISMATCH" if field in float_fields else "OUTCOME_MISMATCH" if name.endswith("OUTCOMES") else "ID_RECONSTRUCTION_MISMATCH", "nearby_context": {"entity_id": identity}})
    return {"level": name, "compared_observations": compared, "matches": compared - len(mismatches), "mismatch_count": len(mismatches), "first_mismatch": mismatches[0] if mismatches else None, "mismatches": mismatches}


def _setup_identity_report(pine_rows: list[dict[str, Any]], pine_terminals: list[dict[str, Any]], python_events: list[dict[str, str]], start_ms: int, end_ms: int) -> dict[str, Any]:
    accepted = {"A_CREATED", "B_RANGE_FROZEN", "B_ARMED"}
    pine = {(row["event_type"], int(row["decision_time"]), row["entity_id"], "") for row in pine_rows if start_ms <= int(row["decision_time"]) <= end_ms}
    pine.update((f"{row['setup']}_TERMINAL", int(row["time"]), row["entity_id"], row["reason"]) for row in pine_terminals if start_ms <= int(row["time"]) <= end_ms)
    python = {(row["event_type"], _iso_ms(row["decision_time"]), row["entity_id"], "") for row in python_events if row["event_type"] in accepted and start_ms <= _iso_ms(row["decision_time"]) <= end_ms}
    python.update((row["event_type"], _iso_ms(row["decision_time"]), row["entity_id"], str(json.loads(row["values_json"]).get("reason", ""))) for row in python_events if row["event_type"] in {"A_TERMINAL", "B_TERMINAL"} and start_ms <= _iso_ms(row["decision_time"]) <= end_ms)
    mismatches = []
    for item in sorted(pine ^ python):
        event_type, timestamp, entity_id, reason = item
        mismatches.append({"timestamp": timestamp, "field": "setup_identity", "pine_value": "PRESENT" if item in pine else "MISSING", "python_value": "PRESENT" if item in python else "MISSING", "absolute_difference": None, "tolerance": 0.0, "category": "ID_RECONSTRUCTION_MISMATCH", "nearby_context": {"event_type": event_type, "entity_id": entity_id, "reason": reason}})
    compared = len(pine | python)
    return {"level": "LEVEL_4_SETUP_IDENTITIES", "compared_observations": compared, "matches": compared - len(mismatches), "mismatch_count": len(mismatches), "first_mismatch": mismatches[0] if mismatches else None, "mismatches": mismatches}


def _combine_reports(name: str, *reports: dict[str, Any]) -> dict[str, Any]:
    mismatches = [item for report in reports for item in report["mismatches"]]
    compared = sum(report["compared_observations"] for report in reports)
    return {"level": name, "compared_observations": compared, "matches": compared - len(mismatches), "mismatch_count": len(mismatches), "first_mismatch": mismatches[0] if mismatches else None, "mismatches": mismatches}


def compare_real_fixture(manifest_path: Path, python_output: Path) -> dict[str, Any]:
    try:
        manifest, pine_series_rows = merge_parity_pages(manifest_path)
        logs = parse_pine_log(manifest_path.parent / manifest.log_file)
        validate_log_metadata(manifest, logs)
        validate_python_run(manifest, python_output)
    except (OSError, KeyError, ValueError, GoldenDataError) as exc:
        return {"status": ParityStatus.REAL_PINE_PARITY_INCOMPLETE.value, "reason": str(exc), "levels": {}}
    start_ms, end_ms = _iso_ms(manifest.comparison_start), _iso_ms(manifest.comparison_end)
    pine_series = {int(row["time_close"]): row for row in pine_series_rows if row["time_close"] is not None and start_ms <= int(row["time_close"]) <= end_ms}
    python_expected = _python_expected_series(python_output)
    python_series = {int(row["time_close"]): row for row in python_expected if start_ms <= int(row["time_close"]) <= end_ms}
    levels = {
        name: _series_level_report(name, fields, pine_series, python_series, manifest.mintick)
        for name, fields in LEVEL_FIELDS.items()
    }
    python_events = _read_csv(python_output / "events.csv")
    levels["LEVEL_4_SETUPS"] = _combine_reports("LEVEL_4_SETUPS", levels.pop("LEVEL_4_SETUPS"), _setup_identity_report(logs["setups"], logs["terminals"], python_events, start_ms, end_ms))
    pine_plans = [row for row in _plan_rows_from_logs(logs["plans"]) if start_ms <= int(row["plan_time"]) <= end_ms]
    python_plans = [row for row in _read_csv(python_output / "plans.csv") if start_ms <= _iso_ms(row["plan_time"]) <= end_ms]
    levels["LEVEL_5_PLANS"] = _record_report("LEVEL_5_PLANS", pine_plans, python_plans, "plan_id", {"net_rr"}, manifest.mintick)
    outcome_names = {"0": "PENDING", "1": "TARGET", "2": "STOP", "3": "AMBIGUOUS", "4": "EXPIRED"}
    compared_plan_ids = {row["plan_id"] for row in pine_plans} | {row["plan_id"] for row in python_plans}
    pine_outcomes = [{**row, "status": outcome_names[row["status"]], "outcome_time": int(row["outcome_time"])} for row in logs["outcomes"] if row["plan_id"] in compared_plan_ids]
    python_outcomes = [row for row in _read_csv(python_output / "outcomes.csv") if row["plan_id"] in compared_plan_ids]
    levels["LEVEL_6_OUTCOMES"] = _record_report("LEVEL_6_OUTCOMES", pine_outcomes, python_outcomes, "plan_id", {"planned_net_rr"}, manifest.mintick)
    mismatch_count = sum(level["mismatch_count"] for level in levels.values())
    evidence_complete = bool(pine_plans) and bool(pine_outcomes) and len(pine_series) == manifest.compared_bars
    status = ParityStatus.REAL_PINE_PARITY_INCOMPLETE if not evidence_complete else ParityStatus.REAL_PINE_PARITY_FAIL if mismatch_count else ParityStatus.REAL_PINE_PARITY_PASS
    return {"status": status.value, "fixture_name": manifest.fixture_name, "compared_bars": len(pine_series), "mismatch_count": mismatch_count, "first_causal_divergence": next((level["first_mismatch"] for level in levels.values() if level["first_mismatch"]), None), "levels": levels}
