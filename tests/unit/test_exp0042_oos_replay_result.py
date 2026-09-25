from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json

from scripts.run_exp0042_oos_replay import PROTOCOL_PATH, build_report
from scripts.validate_exp0042_oos_replay_result import validate_payload


T0 = datetime(2026, 4, 6, tzinfo=timezone.utc)


def _synthetic_reject_report():
    def loader(symbols, start):
        rows = [
            {
                "opportunity_id": f"id-{index}",
                "symbol": f"S{index % 4}",
                "entry_at": (T0 + timedelta(hours=index)).isoformat(),
                "exit_reason": "STOP",
                "net_r_1x": -1.0,
                "net_r_2x": -1.1,
                "net_r_3x": -1.2,
            }
            for index in range(30)
        ]
        return {"PRIMARY": rows, "STALE_SECOND_TOUCH": [], "NO_DAILY_FVG": []}, {
            "PRIMARY": {}, "STALE_SECOND_TOUCH": {}, "NO_DAILY_FVG": {}
        }

    return build_report(partition_loader=loader)


def test_result_validator_recomputes_reject_and_heldout_lock():
    report = _synthetic_reject_report()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    assert all(validate_payload(report, protocol).values())
    assert report["decision"] == "REJECT"
    assert report["held_out_accessed"] is False


def test_result_validator_rejects_false_heldout_access_and_authority():
    report = _synthetic_reject_report()
    protocol = json.loads(PROTOCOL_PATH.read_text(encoding="utf-8"))
    changed = deepcopy(report)
    changed["held_out_accessed"] = True
    changed["live_order_authorized"] = True
    checks = validate_payload(changed, protocol)
    assert checks["held_out_lock_reconciles"] is False
    assert checks["all_runtime_authority_closed"] is False
