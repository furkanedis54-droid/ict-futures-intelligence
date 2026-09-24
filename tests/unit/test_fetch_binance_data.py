from datetime import datetime, timezone
from urllib.error import URLError

from scripts import fetch_binance_data


def test_usdm_fetch_uses_futures_endpoint(monkeypatch) -> None:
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
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr(fetch_binance_data, "urlopen", fake_urlopen)
    rows = fetch_binance_data.fetch_klines(
        "BTCUSDT",
        "1h",
        1,
        market="usdm",
        now=datetime(2026, 9, 18, tzinfo=timezone.utc),
    )

    assert rows == []
    assert captured["url"].startswith("https://fapi.binance.com/fapi/v1/klines?")


def test_fetch_rejects_unknown_market() -> None:
    try:
        fetch_binance_data.fetch_klines(
            "BTCUSDT", "1h", 1, market="invalid",
            now=datetime(2026, 9, 18, tzinfo=timezone.utc),
        )
    except ValueError as exc:
        assert "unsupported market" in str(exc)
    else:
        raise AssertionError("unknown market must be rejected")


def test_fixed_range_retries_transient_connection_failure(monkeypatch) -> None:
    attempts = 0
    sleeps = []

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return b"[]"

    def fake_urlopen(_request, timeout):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise URLError("temporary disconnect")
        return Response()

    monkeypatch.setattr(fetch_binance_data, "urlopen", fake_urlopen)
    monkeypatch.setattr(fetch_binance_data.time, "sleep", sleeps.append)
    now = datetime(2026, 9, 18, tzinfo=timezone.utc)

    rows = fetch_binance_data.fetch_klines_between(
        "BTCUSDT", "1m", now, now.replace(minute=1), market="usdm"
    )

    assert rows == []
    assert attempts == 2
    assert sleeps == [1]
