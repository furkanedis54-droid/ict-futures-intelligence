from __future__ import annotations

import pytest

from adapters.live_readiness_path import build_live_readiness_path


def _inputs() -> dict:
    return {
        "checkpoints": {
            "confirmations": 2,
            "operational_confirmation_target": 30,
            "quote_capture_rate": 1.0,
            "minimum_quote_capture_rate": 0.9,
            "closed_trades": 0,
            "edge_closed_trade_target": 50,
        },
        "derivatives": {
            "live_24h": {"observed": 53, "required": 288, "ready": False},
            "oi_30d": {"observed": 779, "required": 8653, "ready": False},
            "volume": {"observed": 779, "required": 2017, "ready": False},
            "funding": {"observed": 15, "required": 91, "ready": False},
            "annotation_authorized": False,
            "order_authority": False,
        },
        "sealed_launch": {
            "blocker_codes": ["OI_WARMUP_INCOMPLETE"],
            "annotation_authorized": False,
            "order_authority": False,
        },
        "reliable_altcoins": {
            "soak": {
                "span_seconds": 36000,
                "required_span_seconds": 86400,
                "gates": {"minimum_span": False},
            },
            "census": {"observed_days": 2, "required_days": 14},
            "execution_quality": {
                "bucket_stability_diagnostics": {
                    "observed_bucket_count": 2,
                    "required_bucket_count": 56,
                }
            },
            "real_order_submission": False,
        },
    }


def test_projection_separates_lanes_and_never_grants_live_authority() -> None:
    report = build_live_readiness_path(**_inputs())

    assert report["status"] == "NOT_READY_FOR_LIMITED_LIVE_REVIEW"
    assert report["live_order_authorized"] is False
    assert report["automatic_promotion"] is False
    assert set(report["lanes"]) == {
        "active_htf_baseline",
        "derivative_research_candidate",
        "discovery_breadth",
        "final_controls",
    }
    derivative = report["lanes"]["derivative_research_candidate"]["steps"]
    assert derivative[0]["id"] == "DERIVATIVE_SEAL_INTEGRITY"
    assert derivative[0]["ready"] is True
    assert derivative[-1]["status"] == "LOCKED_BEHIND_PRIOR_GATE"


def test_projection_surfaces_seal_mismatch_as_operational_blocker() -> None:
    inputs = _inputs()
    inputs["sealed_launch"]["blocker_codes"] = [
        "FROZEN_SOURCE_HASH_MISMATCH",
        "FROZEN_SOURCE_HASH_MISMATCH",
    ]
    report = build_live_readiness_path(**inputs)
    seal = report["lanes"]["derivative_research_candidate"]["steps"][0]

    assert seal["status"] == "OPERATIONAL_BLOCKER"
    assert seal["observed"] == 2
    assert seal["ready"] is False


def test_projection_fails_closed_on_nested_order_authority() -> None:
    inputs = _inputs()
    inputs["derivatives"]["order_authority"] = True

    with pytest.raises(ValueError, match="read-only boundary"):
        build_live_readiness_path(**inputs)


def test_natural_derivative_completion_only_opens_explicit_review() -> None:
    inputs = _inputs()
    for field in ("live_24h", "oi_30d", "volume", "funding"):
        inputs["derivatives"][field]["observed"] = inputs["derivatives"][field][
            "required"
        ]
        inputs["derivatives"][field]["ready"] = True
    inputs["sealed_launch"]["status"] = "READY_FOR_EXPLICIT_ANNOTATION_REVIEW"

    report = build_live_readiness_path(**inputs)
    steps = report["lanes"]["derivative_research_candidate"]["steps"]
    preflight = next(step for step in steps if step["id"] == "DERIVATIVE_BLIND_PREFLIGHT")

    assert preflight["status"] == "READY_FOR_EXPLICIT_REVIEW"
    assert preflight["ready"] is False
    assert report["live_order_authorized"] is False
