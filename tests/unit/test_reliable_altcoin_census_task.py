import json

from scripts import run_reliable_altcoin_census_task as task


def test_scheduled_census_records_success(monkeypatch, tmp_path) -> None:
    status = tmp_path / "status.json"
    monkeypatch.setattr(task, "STATUS", status)
    monkeypatch.setattr(task, "run_census", lambda argv: 0)
    monkeypatch.setattr(task, "run_longitudinal", lambda argv: 0)

    assert task.main() == 0
    payload = json.loads(status.read_text(encoding="utf-8"))
    assert payload["status"] == "COMPLETE"
    assert payload["authority"] == "OBSERVATION_ONLY"
    assert payload["real_order_submission"] is False


def test_scheduled_census_records_visible_failure(monkeypatch, tmp_path) -> None:
    status = tmp_path / "status.json"
    monkeypatch.setattr(task, "STATUS", status)

    def fail(argv):
        raise RuntimeError("synthetic census failure")

    monkeypatch.setattr(task, "run_census", fail)
    monkeypatch.setattr(task, "run_longitudinal", lambda argv: 0)
    assert task.main() == 1
    payload = json.loads(status.read_text(encoding="utf-8"))
    assert payload["status"] == "FAILED"
    assert payload["error_type"] == "RuntimeError"
    assert payload["error"] == "synthetic census failure"
    assert payload["real_order_submission"] is False


def test_scheduled_census_records_longitudinal_failure(monkeypatch, tmp_path) -> None:
    status = tmp_path / "status.json"
    monkeypatch.setattr(task, "STATUS", status)
    monkeypatch.setattr(task, "run_census", lambda argv: 0)

    def fail(argv):
        raise RuntimeError("synthetic longitudinal failure")

    monkeypatch.setattr(task, "run_longitudinal", fail)
    assert task.main() == 1
    payload = json.loads(status.read_text(encoding="utf-8"))
    assert payload["status"] == "FAILED"
    assert payload["error_type"] == "RuntimeError"
    assert payload["error"] == "synthetic longitudinal failure"
    assert payload["real_order_submission"] is False
