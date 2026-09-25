import csv
from datetime import datetime, timedelta, timezone

from scripts.register_exp0038_funding_cohort import audit_csv, fetch_funding_between


def test_funding_fetch_paginates_by_last_timestamp(monkeypatch) -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    payloads = [
        [
            {"fundingTime": int((start + timedelta(hours=8 * i)).timestamp() * 1000), "fundingRate": "0.0001", "markPrice": "100"}
            for i in range(1000)
        ],
        [{"fundingTime": int((start + timedelta(hours=8000)).timestamp() * 1000), "fundingRate": "-0.0002", "markPrice": "101"}],
    ]
    calls = []

    class Response:
        def __init__(self, value):
            self.value = value
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return None
        def read(self):
            import json
            return json.dumps(self.value).encode()

    def fake_open(request, timeout):
        calls.append(request.full_url)
        return Response(payloads[len(calls) - 1])

    monkeypatch.setattr("scripts.register_exp0038_funding_cohort.urlopen", fake_open)
    monkeypatch.setattr("scripts.register_exp0038_funding_cohort.time.sleep", lambda _value: None)
    rows = fetch_funding_between(
        "BTCUSDT", start, start + timedelta(hours=8001)
    )

    assert len(rows) == 1001
    assert len(calls) == 2
    assert "startTime=" in calls[1]


def test_funding_audit_accepts_variable_cadence_and_rejects_large_gap(tmp_path) -> None:
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    path = tmp_path / "funding.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=("funding_time", "funding_rate", "mark_price"))
        writer.writeheader()
        for hours in (4, 8, 16, 20):
            writer.writerow({
                "funding_time": (start + timedelta(hours=hours)).isoformat().replace("+00:00", "Z"),
                "funding_rate": "0.0001",
                "mark_price": "100",
            })

    valid = audit_csv(path, start, start + timedelta(hours=24), 12)
    invalid = audit_csv(path, start, start + timedelta(hours=40), 12)

    assert valid["valid"] is True
    assert valid["maximum_internal_gap_hours"] == 8.0
    assert invalid["valid"] is False
    assert invalid["last_boundary_gap_hours"] == 20.0
