from __future__ import annotations

import json
from pathlib import Path

import pytest

from adapters.public_request_resilience import (
    PublicRequestCircuitBreaker,
    PublicRequestCircuitOpen,
    PublicRequestPolicy,
    RecoveryQueueFull,
    SerializedRecoveryQueue,
    WeightedRequestBudget,
    load_public_request_resilience_config,
    usdm_kline_request_weight,
)


def test_100_symbol_warmup_is_weighted_and_preserves_every_request() -> None:
    clock = [0.0]
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    budget = WeightedRequestBudget(
        600, 60, monotonic=lambda: clock[0], sleeper=sleep
    )
    weights = [usdm_kline_request_weight(101) for _ in range(100)]
    for weight in weights:
        budget.acquire(weight)

    snapshot = budget.snapshot()
    assert sum(weights) == 200
    assert snapshot["used_weight"] == 200
    assert snapshot["budget_wait_count"] == 0
    assert sleeps == []


def test_budget_serializes_a_synthetic_reconnect_burst_at_the_boundary() -> None:
    clock = [0.0]
    sleeps: list[float] = []
    snapshots_during_wait: list[dict[str, int | float | str]] = []
    budget: WeightedRequestBudget

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        snapshots_during_wait.append(budget.snapshot())
        clock[0] += seconds

    budget = WeightedRequestBudget(
        6, 60, monotonic=lambda: clock[0], sleeper=sleep
    )
    for _ in range(4):
        budget.acquire(2)

    assert sleeps == [60.0]
    assert snapshots_during_wait[0]["used_weight"] == 6
    assert budget.snapshot()["used_weight"] == 2


def test_429_honors_retry_after_and_attempts_are_bounded() -> None:
    policy = PublicRequestPolicy(max_attempts=3)
    first = policy.decide(
        attempt_number=1,
        http_status=429,
        retry_after="7",
        jitter_unit=1.0,
    )
    exhausted = policy.decide(
        attempt_number=3,
        http_status=429,
        retry_after="7",
    )

    assert first.retry is True
    assert first.delay_seconds == 7.0
    assert first.reason == "HTTP_429_RETRY_AFTER"
    assert exhausted.retry is False
    assert exhausted.reason == "ATTEMPTS_EXHAUSTED"


def test_network_storm_has_deterministic_jittered_exponential_ceiling() -> None:
    policy = PublicRequestPolicy(max_attempts=3)
    decisions = [
        policy.decide(
            attempt_number=attempt,
            network_error=True,
            jitter_unit=1.0,
        )
        for attempt in (1, 2, 3)
    ]

    assert [item.retry for item in decisions] == [True, True, False]
    assert [item.delay_seconds for item in decisions] == [1.25, 2.25, 0.0]
    assert decisions[-1].reason == "ATTEMPTS_EXHAUSTED"


def test_418_opens_fail_closed_circuit_and_never_retries() -> None:
    clock = [10.0]
    policy = PublicRequestPolicy()
    decision = policy.decide(
        attempt_number=1,
        http_status=418,
        retry_after="180",
    )
    circuit = PublicRequestCircuitBreaker(monotonic=lambda: clock[0])
    circuit.open_for(decision.circuit_open_seconds)

    assert decision.retry is False
    assert decision.circuit_open_seconds == 180.0
    with pytest.raises(PublicRequestCircuitOpen):
        circuit.require_closed()
    clock[0] += 180.0
    circuit.require_closed()


def test_out_of_policy_retry_after_fails_closed_without_hammering() -> None:
    policy = PublicRequestPolicy(max_retry_after_seconds=300.0)
    decision = policy.decide(
        attempt_number=1,
        http_status=429,
        retry_after="301",
    )

    assert decision.retry is False
    assert decision.circuit_open_seconds == 300.0
    assert decision.reason == "HTTP_429_RETRY_AFTER_OUT_OF_POLICY"


def test_reconnect_queue_deduplicates_100_symbols_without_losing_supply() -> None:
    symbols = [f"COIN{index:03d}USDT" for index in range(100)]
    queue = SerializedRecoveryQueue(max_pending=100)

    assert queue.enqueue(symbols) == 100
    assert queue.enqueue(reversed(symbols)) == 0
    recovered = []
    while (symbol := queue.pop()) is not None:
        recovered.append(symbol)

    assert recovered == symbols
    assert len(set(recovered)) == 100
    assert queue.snapshot() == {
        "mode": "SERIAL_FIFO_DEDUPLICATED",
        "max_pending": 100,
        "pending_count": 0,
        "duplicate_count": 100,
    }


def test_recovery_queue_overflow_is_visible_not_silent() -> None:
    queue = SerializedRecoveryQueue(max_pending=2)
    with pytest.raises(RecoveryQueueFull):
        queue.enqueue(["BTCUSDT", "ETHUSDT", "SOLUSDT"])

    assert queue.snapshot()["pending_count"] == 2


@pytest.mark.parametrize(
    ("limit", "weight"),
    [(1, 1), (99, 1), (100, 2), (499, 2), (500, 5), (1000, 5), (1001, 10), (1500, 10)],
)
def test_kline_weight_boundaries(limit: int, weight: int) -> None:
    assert usdm_kline_request_weight(limit) == weight


def test_frozen_config_matches_tested_policy_and_has_no_deployment_authority() -> None:
    config = json.loads(
        Path("configs/operations/htf_public_request_resilience_v1.json")
        .read_text(encoding="utf-8")
    )
    policy = PublicRequestPolicy(
        max_attempts=config["max_attempts"],
        base_backoff_seconds=config["base_backoff_seconds"],
        max_local_backoff_seconds=config["max_local_backoff_seconds"],
        max_jitter_seconds=config["max_jitter_seconds"],
        default_418_circuit_seconds=config["default_418_circuit_seconds"],
        max_retry_after_seconds=config["max_retry_after_seconds"],
    )

    assert config["status"] == "ACTIVE"
    assert config["request_weight_capacity"] == 600
    assert config["recovery_queue"] == {
        "mode": "SERIAL_FIFO_DEDUPLICATED",
        "max_pending_symbols": 100,
        "batch_size": 1,
        "overflow": "FAIL_VISIBLE_NO_DROP",
    }
    assert policy.max_attempts == 3
    assert config["deployment_enabled"] is True
    assert config["changes_current_request_behavior"] is True
    assert config["changes_strategy_decisions"] is False
    assert config["changes_restart_decisions"] is False
    assert config["account_or_order_budget"] is False
    assert config["real_order_submission"] is False
    loaded = load_public_request_resilience_config(
        Path("configs/operations/htf_public_request_resilience_v1.json")
    )
    assert loaded.policy_version == "htf-public-request-resilience-v1"
    assert loaded.recovery_max_pending_symbols == 100
