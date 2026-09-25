"""Validate the bounded EXP-0039 aggregate post-mortem."""

from __future__ import annotations

import json

try:
    from scripts.run_exp0039_development_postmortem import (
        CONTRACT_PATH,
        REPORT_PATH,
        ROOT,
        analyze,
        sha256,
    )
except ModuleNotFoundError:
    from run_exp0039_development_postmortem import (
        CONTRACT_PATH,
        REPORT_PATH,
        ROOT,
        analyze,
        sha256,
    )


def main() -> int:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    source_path = ROOT / contract["source_report"]
    if sha256(source_path) != contract["source_sha256"]:
        raise ValueError("EXP-0038 report hash drift")
    source = json.loads(source_path.read_text(encoding="utf-8"))
    actual = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    expected = analyze(source, contract)
    if actual != expected:
        raise ValueError("EXP-0039 report is not the deterministic contract result")
    if actual["held_out_accessed"]:
        raise ValueError("Held-out outcomes must remain sealed")
    if actual["promotion_authorized"] or actual["runtime_change_authorized"]:
        raise ValueError("Diagnostic report cannot authorize promotion or runtime change")
    print(json.dumps({"status": "VALID", "decision": actual["terminal_decision"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
