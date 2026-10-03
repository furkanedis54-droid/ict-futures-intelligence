from __future__ import annotations

from math import floor
from typing import Iterable, Sequence

from .models import Candle, CostGeometry, Direction


def pine_round_positive(value: float) -> int:
    return floor(value + 0.5)


def true_range(candle: Candle, previous_close: float | None) -> float | None:
    if previous_close is None:
        return None
    return max(candle.high - candle.low, abs(candle.high - previous_close), abs(candle.low - previous_close))


def pine_rma(values: Sequence[float | None], length: int) -> list[float | None]:
    """Pine ta.rma compatible seed/recursion for a series with initial NA values."""
    if length <= 0:
        raise ValueError("RMA length must be positive")
    output: list[float | None] = []
    accepted: list[float] = []
    previous: float | None = None
    alpha = 1.0 / length
    for value in values:
        if value is None:
            output.append(previous)
            continue
        if previous is None:
            accepted.append(value)
            if len(accepted) < length:
                output.append(None)
                continue
            previous = sum(accepted[-length:]) / length
        else:
            previous = alpha * value + (1.0 - alpha) * previous
        output.append(previous)
    return output


def simple_moving_average(values: Sequence[float | None], length: int) -> list[float | None]:
    """Pine-compatible SMA: NA observations are ignored, not zero-filled."""
    result: list[float | None] = []
    accepted: list[float] = []
    for value in values:
        if value is not None:
            accepted.append(value)
            if len(accepted) > length:
                accepted.pop(0)
        result.append(sum(accepted) / length if len(accepted) == length else None)
    return result


def directional_efficiency(closes: Sequence[float], length: int) -> list[float | None]:
    changes: list[float | None] = [None]
    changes.extend(abs(closes[index] - closes[index - 1]) for index in range(1, len(closes)))
    path_sma = simple_moving_average(changes, length)
    output: list[float | None] = []
    for index, average in enumerate(path_sma):
        if average is None or index < length:
            output.append(None)
            continue
        path = average * length
        net = abs(closes[index] - closes[index - length])
        output.append(0.0 if path == 0.0 else net / path)
    return output


def prior_rvol(volumes: Sequence[float | None], length: int) -> list[float | None]:
    baseline = simple_moving_average(volumes, length)
    output: list[float | None] = []
    for index, volume in enumerate(volumes):
        prior = baseline[index - 1] if index > 0 else None
        output.append(volume / prior if volume is not None and volume > 0 and prior is not None and prior > 0 else None)
    return output


def cost_geometry(
    direction: Direction,
    entry: float,
    stop: float,
    target: float,
    entry_rate: float,
    exit_rate: float,
) -> CostGeometry:
    gross_risk = entry - stop if direction == Direction.LONG else stop - entry
    gross_reward = target - entry if direction == Direction.LONG else entry - target
    target_cost = entry * entry_rate + target * exit_rate
    stop_cost = entry * entry_rate + stop * exit_rate
    net_reward = gross_reward - target_cost
    net_risk = gross_risk + stop_cost
    net_rr = net_reward / net_risk if net_reward > 0 and net_risk > 0 else None
    return CostGeometry(gross_risk, gross_reward, target_cost, stop_cost, net_reward, net_risk, net_rr)


def vote(value: float | None, positive: float, negative: float) -> int:
    if value is None:
        return 0
    return 1 if value >= positive else -1 if value <= negative else 0


def momentum_vote(direction: Direction, open_price: float, close_price: float, previous_atr: float | None, threshold: float, tick: float) -> int:
    if previous_atr is None or previous_atr <= tick:
        return 0
    signed_body = close_price - open_price if direction == Direction.LONG else open_price - close_price
    return 1 if signed_body / previous_atr >= threshold else -1 if signed_body <= 0 else 0


def strong_quality(momentum: int, participation: int, context: int) -> bool:
    positives = sum(value == 1 for value in (momentum, participation, context))
    return positives >= 2 and -1 not in (momentum, participation, context) and (momentum == 1 or participation == 1)


def nearest_target(direction: Direction, reference: float, highs: dict[int, float], lows: dict[int, float]) -> tuple[float | None, int | None]:
    candidates = highs if direction == Direction.LONG else lows
    eligible = [(level_id, price) for level_id, price in candidates.items() if price > reference] if direction == Direction.LONG else [(level_id, price) for level_id, price in candidates.items() if price < reference]
    if not eligible:
        return None, None
    level_id, price = min(eligible, key=lambda item: item[1]) if direction == Direction.LONG else max(eligible, key=lambda item: item[1])
    return price, level_id


def mean(values: Iterable[float]) -> float | None:
    materialized = list(values)
    return sum(materialized) / len(materialized) if materialized else None
