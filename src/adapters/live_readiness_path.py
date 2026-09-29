"""Fail-closed, read-only projection of the path to a limited-live review."""

from __future__ import annotations

from typing import Any


def _progress_step(
    step_id: str,
    label: str,
    observed: int | float,
    required: int | float,
    *,
    ready: bool | None = None,
) -> dict[str, Any]:
    ready = observed >= required if ready is None else ready
    return {
        "id": step_id,
        "label": label,
        "status": "COMPLETE" if ready else "WAITING_NATURAL_EVIDENCE",
        "observed": observed,
        "required": required,
        "progress": min(float(observed) / float(required), 1.0) if required else 0.0,
        "ready": bool(ready),
    }


def _locked(step_id: str, label: str, reason: str) -> dict[str, Any]:
    return {
        "id": step_id,
        "label": label,
        "status": "LOCKED_BEHIND_PRIOR_GATE",
        "reason": reason,
        "ready": False,
    }


def build_live_readiness_path(
    *,
    checkpoints: dict[str, Any],
    derivatives: dict[str, Any],
    sealed_launch: dict[str, Any],
    reliable_altcoins: dict[str, Any],
) -> dict[str, Any]:
    """Describe independent evidence lanes without granting promotion authority."""
    if (
        derivatives.get("annotation_authorized") is not False
        or derivatives.get("order_authority") is not False
        or sealed_launch.get("annotation_authorized") is not False
        or sealed_launch.get("order_authority") is not False
        or reliable_altcoins.get("real_order_submission") is not False
    ):
        raise ValueError("live readiness inputs cross the read-only boundary")

    confirmations = int(checkpoints["confirmations"])
    confirmation_target = int(checkpoints["operational_confirmation_target"])
    closed_trades = int(checkpoints["closed_trades"])
    closed_target = int(checkpoints["edge_closed_trade_target"])
    quote_rate = checkpoints.get("quote_capture_rate")
    quote_target = float(checkpoints["minimum_quote_capture_rate"])
    quote_ready = quote_rate is not None and float(quote_rate) >= quote_target

    cost_stress_step = (
        {
            "id": "HTF_COST_STRESS_REVIEW",
            "label": "1x/2x/3x maliyet ve drawdown incelemesi",
            "status": "READY_FOR_REVIEW",
            "reason": "50 kapanmis forward trade mevcut; sonuc incelemesi otomatik degildir",
            "ready": False,
        }
        if closed_trades >= closed_target
        else _locked(
            "HTF_COST_STRESS_REVIEW",
            "1x/2x/3x maliyet ve drawdown incelemesi",
            "50 kapanmis forward trade tamamlanmadi",
        )
    )
    active_steps = [
        _progress_step(
            "HTF_FORWARD_CONFIRMATIONS",
            "Gercek forward confirmation",
            confirmations,
            confirmation_target,
        ),
        _progress_step(
            "HTF_QUOTE_CAPTURE",
            "Quote capture orani",
            float(quote_rate or 0.0),
            quote_target,
            ready=quote_ready,
        ),
        _progress_step(
            "HTF_CLOSED_TRADES",
            "Kapanmis forward trade",
            closed_trades,
            closed_target,
        ),
        cost_stress_step,
    ]

    derivative_progress = [
        ("DERIVATIVE_LIVE_24H", "24 saat kesintisiz LIVE", derivatives.get("live_24h", {})),
        ("DERIVATIVE_OI_30D", "30 gun OI paneli", derivatives.get("oi_30d", {})),
        ("DERIVATIVE_VOLUME", "Hacim baseline", derivatives.get("volume", {})),
        ("DERIVATIVE_FUNDING", "Funding yerlesimleri", derivatives.get("funding", {})),
    ]
    derivative_steps = [
        _progress_step(
            step_id,
            label,
            float(item.get("observed", 0)),
            float(item.get("required", 1)),
            ready=bool(item.get("ready", False)),
        )
        for step_id, label, item in derivative_progress
    ]
    hash_mismatches = sum(
        code == "FROZEN_SOURCE_HASH_MISMATCH"
        for code in sealed_launch.get("blocker_codes", [])
    )
    derivative_steps.insert(
        0,
        {
            "id": "DERIVATIVE_SEAL_INTEGRITY",
            "label": "Muhur kaynak butunlugu",
            "status": "COMPLETE" if hash_mismatches == 0 else "OPERATIONAL_BLOCKER",
            "observed": hash_mismatches,
            "required": 0,
            "ready": hash_mismatches == 0,
        },
    )
    natural_derivative_ready = all(step["ready"] for step in derivative_steps)
    blind_preflight_step = (
        {
            "id": "DERIVATIVE_BLIND_PREFLIGHT",
            "label": "Tek seferlik outcome-blind preflight",
            "status": "READY_FOR_EXPLICIT_REVIEW",
            "reason": "Hazirlik yetki degildir; acik mimar incelemesi gerekir",
            "ready": False,
        }
        if natural_derivative_ready
        and sealed_launch.get("status") == "READY_FOR_EXPLICIT_ANNOTATION_REVIEW"
        else _locked(
            "DERIVATIVE_BLIND_PREFLIGHT",
            "Tek seferlik outcome-blind preflight",
            "Tum dogal veri kapilari ve acik mimar incelemesi gerekli",
        )
    )
    derivative_steps.extend(
        [
            blind_preflight_step,
            _locked(
                "DERIVATIVE_OOS",
                "Maliyet-duyarli kronolojik OOS",
                "Blind preflight gecmeden sonuc verisi acilmaz",
            ),
            _locked(
                "DERIVATIVE_FORWARD",
                "Izole forward 30/50 kaniti",
                "OOS kapisi gecmeden runtime adayi olamaz",
            ),
        ]
    )

    soak = reliable_altcoins.get("soak", {})
    census = reliable_altcoins.get("census", {})
    stability = (
        reliable_altcoins.get("execution_quality", {})
        .get("bucket_stability_diagnostics", {})
    )
    observed_buckets = int(stability.get("observed_bucket_count", 0))
    required_buckets = int(stability.get("required_bucket_count", 56))
    discovery_steps = [
        _progress_step(
            "DISCOVERY_SOAK",
            "Reliable-altcoin 24 saat soak",
            float(soak.get("span_seconds", 0)),
            float(soak.get("required_span_seconds", 86400)),
            ready=bool(soak.get("gates", {}).get("minimum_span", False)),
        ),
        _progress_step(
            "DISCOVERY_CENSUS",
            "Longitudinal census gunu",
            int(census.get("observed_days", 0)),
            int(census.get("required_days", 14)),
        ),
        _progress_step(
            "DISCOVERY_EXECUTION_ROTATION",
            "Execution kalite bucket'i",
            observed_buckets,
            required_buckets,
        ),
    ]

    final_steps = [
        _locked(
            "DEMO_RECONCILIATION",
            "Demo venue emir-state reconciliation",
            "Strateji kaniti tamamlanmadi; kimlik bilgisi ve acik yetki gerekir",
        ),
        {
            "id": "EXPLICIT_LIMITED_LIVE_APPROVAL",
            "label": "Minimum risk + kill-switch ile acik kullanici onayi",
            "status": "EXPLICIT_USER_APPROVAL_REQUIRED",
            "ready": False,
        },
    ]
    blockers = [step["id"] for step in active_steps if not step["ready"]]
    blockers.extend(step["id"] for step in derivative_steps if not step["ready"])
    blockers.extend(step["id"] for step in discovery_steps if not step["ready"])
    blockers.extend(step["id"] for step in final_steps if not step["ready"])
    return {
        "schema_version": 1,
        "status": "NOT_READY_FOR_LIMITED_LIVE_REVIEW",
        "lanes": {
            "active_htf_baseline": {
                "role": "CURRENT_FORWARD_EVIDENCE",
                "steps": active_steps,
            },
            "derivative_research_candidate": {
                "role": "SEPARATE_CONDITIONAL_RESEARCH_PATH",
                "steps": derivative_steps,
            },
            "discovery_breadth": {
                "role": "UNIVERSE_AND_EXECUTION_QUALITY_NOT_EDGE_PROOF",
                "steps": discovery_steps,
            },
            "final_controls": {
                "role": "NEVER_AUTOMATIC",
                "steps": final_steps,
            },
        },
        "blocking_step_ids": blockers,
        "automatic_promotion": False,
        "live_order_authorized": False,
        "changes_strategy_decisions": False,
        "projection_is_not_profitability_or_readiness_guarantee": True,
    }
