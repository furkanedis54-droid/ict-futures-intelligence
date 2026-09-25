import csv
from datetime import datetime, timedelta, timezone
from scripts.run_exp0038_minute_anomaly_audit import RollingMedian, audit_dataset


def test_rolling_median_uses_bounded_trailing_window() -> None:
    window = RollingMedian(3)
    for value in (3.0, 1.0, 2.0):
        window.add(value)
    assert window.median() == 2.0
    window.add(10.0)
    assert window.median() == 2.0


def test_anomaly_audit_labels_extreme_without_rewriting_raw_rows(tmp_path) -> None:
    path = tmp_path / "minute.csv"
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    rows = []
    close = 100.0
    for index in range(125):
        event = start + timedelta(minutes=index)
        next_close = close * 1.001
        high = max(close, next_close) + 0.01
        low = min(close, next_close) - 0.01
        if index == 124:
            next_close = close * 1.06
            high = next_close + 1.0
            low = close - 0.01
        rows.append({
            "timestamp": event.isoformat().replace("+00:00", "Z"),
            "open": str(close), "high": str(high), "low": str(low),
            "close": str(next_close), "volume": "10",
            "available_at": (event + timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
        })
        close = next_close
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    policy = {
        "suspect_labels": {
            "ZERO_VOLUME": {"condition": "volume == 0"},
            "OPEN_DISCONTINUITY": {"absolute_open_to_previous_close_fraction_gte": "0.01"},
            "EXTREME_CLOSE_JUMP": {"absolute_close_return_gte": "0.05", "trailing_median_multiple_gte": "12", "lookback_bars": 1440, "minimum_history_bars": 120},
            "EXTREME_INTRABAR_RANGE": {"range_over_previous_close_gte": "0.05", "trailing_median_multiple_gte": "20", "lookback_bars": 1440, "minimum_history_bars": 120},
            "STALE_OHLC_RUN": {"consecutive_identical_ohlc_bars_gte": 5},
        }
    }

    result = audit_dataset(path, "BTCUSDT", policy)

    assert result["rows"] == 125
    assert result["hard_fail_total"] == 0
    assert result["suspect_label_counts"]["EXTREME_CLOSE_JUMP"] == 1
    assert result["suspect_label_counts"]["EXTREME_INTRABAR_RANGE"] == 1
    assert len(result["suspect_timestamps"]) == 1
    assert path.read_text(encoding="utf-8").count("\n") == 126
