import csv
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from scripts import fetch_binance_data
from scripts.register_exp0038_minute_cohort import audit_csv
from scripts.validate_exp0038_minute_cohort import CONTRACT_PATH, evaluate


CONTRACT = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def write_fixture(path: Path, times: list[datetime]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fetch_binance_data.CSV_FIELDS)
        writer.writeheader()
        for event_time in times:
            writer.writerow({
                "timestamp": event_time.isoformat().replace("+00:00", "Z"),
                "open": "100", "high": "101", "low": "99", "close": "100",
                "volume": "1",
                "available_at": (event_time + timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
            })


def test_registered_contract_is_valid_and_fail_closed() -> None:
    result = evaluate(deepcopy(CONTRACT))

    assert result["status"] == "ACQUISITION_READY_NOT_MATERIALIZED"
    assert all(result["checks"].values())
    assert result["outcome_replay_authorized"] is False
    assert result["production_authorized"] is False


def test_contract_rejects_symbol_leak_between_partitions() -> None:
    contract = deepcopy(CONTRACT)
    contract["selection"]["held_out_symbols"].append("BTCUSDT")

    result = evaluate(contract)

    assert result["status"] == "MINUTE_COHORT_INVALID"
    assert result["checks"]["development_and_held_out_partition_cohort"] is False


def test_csv_audit_detects_gap_and_accepts_exact_prefix() -> None:
    fixture_dir = Path("artifacts/test-exp0038-minute-cohort")
    fixture_dir.mkdir(parents=True, exist_ok=True)
    valid_path = fixture_dir / "valid.csv"
    gap_path = fixture_dir / "gap.csv"
    try:
        write_fixture(valid_path, [START, START + timedelta(minutes=1), START + timedelta(minutes=2)])
        valid = audit_csv(valid_path, START, START + timedelta(minutes=3))
        assert valid["valid"] is True

        write_fixture(gap_path, [START, START + timedelta(minutes=2)])
        gap = audit_csv(gap_path, START, START + timedelta(minutes=3))
        assert gap["valid"] is False
        assert gap["missing_minutes"] == 1
    finally:
        valid_path.unlink(missing_ok=True)
        gap_path.unlink(missing_ok=True)


def test_usdm_fixed_range_uses_half_open_boundary_and_1500_limit(monkeypatch) -> None:
    captured = {}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return b"[]"

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        return Response()

    monkeypatch.setattr(fetch_binance_data, "urlopen", fake_urlopen)
    end = START + timedelta(minutes=3)
    assert fetch_binance_data.fetch_klines_between("BTCUSDT", "1m", START, end, market="usdm") == []
    query = parse_qs(urlparse(captured["url"]).query)
    assert query["limit"] == ["1500"]
    assert int(query["startTime"][0]) == int(START.timestamp() * 1000)
    assert int(query["endTime"][0]) == int(end.timestamp() * 1000) - 1
