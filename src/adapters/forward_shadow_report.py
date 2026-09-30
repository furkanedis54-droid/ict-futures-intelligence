"""Deterministic, read-only reporting over prospective HTF journal facts."""

from __future__ import annotations

import sqlite3
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Any, Iterable


LIFECYCLE_STAGES = (
    "ARMED",
    "CONFIRMED",
    "ACTIONABLE",
    "MISSED",
    "INVALIDATED",
    "EXPIRED",
)
PAPER_STATUSES = (
    "FILLED",
    "PARTIALLY_FILLED",
    "CANCELED",
    "REJECTED",
    "EXPIRED",
)
SCHEDULING_VERDICTS = (
    "DIRECT_MARKET",
    "TWAP_CANDIDATE",
    "VETO_INSUFFICIENT_DEPTH",
)


def _rows(connection: sqlite3.Connection, sql: str) -> list[dict[str, Any]]:
    return [dict(row) for row in connection.execute(sql)]


def _rate(numerator: int, denominator: int) -> dict[str, int | float | None]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "rate": numerator / denominator if denominator else None,
    }


def _utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("forward timestamps must be timezone-aware")
    return parsed.astimezone(timezone.utc)


def _performance(values: Iterable[float]) -> dict[str, int | float | None]:
    returns = [float(value) for value in values]
    if not returns:
        return {
            "count": 0,
            "net_r": None,
            "net_expectancy_r": None,
            "profit_factor": None,
            "max_drawdown_r": None,
        }
    gains = sum(value for value in returns if value > 0)
    losses = abs(sum(value for value in returns if value < 0))
    equity = peak = max_drawdown = 0.0
    for value in returns:
        equity += value
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, peak - equity)
    return {
        "count": len(returns),
        "net_r": sum(returns),
        "net_expectancy_r": sum(returns) / len(returns),
        "profit_factor": gains / losses if losses > 0 else None,
        "max_drawdown_r": max_drawdown,
    }


def _latest_observations(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    latest: dict[str, dict[str, Any]] = {}
    for row in sorted(rows, key=lambda item: (item["observed_at"], item["id"])):
        latest[row["trade_id"]] = row
    return latest


def build_forward_shadow_report(connection: sqlite3.Connection) -> dict[str, Any]:
    """Build one point-in-time report without changing journal state.

    The output intentionally contains explicit denominators and returns ``None``
    for performance metrics when no eligible closed sample exists.
    """

    events = _rows(connection, "SELECT * FROM htf_shadow_events")
    quotes = _rows(connection, "SELECT * FROM htf_shadow_quote_assessments")
    plans = _rows(connection, "SELECT * FROM htf_shadow_trade_plans")
    observations = _rows(connection, "SELECT * FROM htf_shadow_trade_observations")
    l1_rows = _rows(connection, "SELECT * FROM htf_l1_execution_snapshots")
    depth_rows = _rows(connection, "SELECT * FROM htf_depth_execution_snapshots")
    paper_rows = _rows(connection, "SELECT * FROM paper_order_events")
    portfolio_rows = _rows(connection, "SELECT * FROM portfolio_risk_decisions")
    scheduling_rows = _rows(connection, "SELECT * FROM execution_scheduling_decisions")
    stress_rows = _rows(connection, "SELECT * FROM htf_cost_stress_results")
    gap_rows = _rows(connection, "SELECT * FROM collector_data_gaps")
    strategy_evaluations = _rows(
        connection, "SELECT * FROM htf_strategy_evaluations"
    )

    stage_ids: dict[str, set[str]] = {stage: set() for stage in LIFECYCLE_STAGES}
    for event in events:
        event_type = str(event["event_type"])
        if event_type in stage_ids:
            identity = (
                event.get("confirmed_signal_id")
                if event_type == "CONFIRMED"
                else event["base_signal_id"]
            )
            if identity:
                stage_ids[event_type].add(str(identity))
    for quote in quotes:
        stage = str(quote["stage"])
        if stage in stage_ids:
            stage_ids[stage].add(str(quote["confirmation_signal_id"]))

    confirmation_ids = stage_ids["CONFIRMED"]
    confirmation_ids_by_quality: dict[str, set[str]] = defaultdict(set)
    for event in events:
        if event["event_type"] != "CONFIRMED" or not event.get("confirmed_signal_id"):
            continue
        quality = str(event.get("collection_quality") or "UNKNOWN")
        confirmation_ids_by_quality[quality].add(str(event["confirmed_signal_id"]))
    live_confirmation_ids = confirmation_ids_by_quality["LIVE"]
    recovered_confirmation_ids = confirmation_ids_by_quality["RECOVERED"]
    unknown_confirmation_ids = confirmation_ids - live_confirmation_ids - recovered_confirmation_ids
    quote_ids = {str(row["confirmation_signal_id"]) for row in quotes}
    l1_ids = {str(row["confirmation_signal_id"]) for row in l1_rows}
    depth_ids = {str(row["confirmation_signal_id"]) for row in depth_rows}
    confirmation_count = len(live_confirmation_ids)

    order_ids = {str(row["order_id"]) for row in paper_rows}
    paper_counts = {
        status: len({str(row["order_id"]) for row in paper_rows if row["status"] == status})
        for status in PAPER_STATUSES
    }
    paper_lifecycle = {
        status: _rate(count, len(order_ids)) for status, count in paper_counts.items()
    }
    paper_lifecycle["orders"] = len(order_ids)
    paper_lifecycle["definition"] = (
        "Per-order occurrence rates; PARTIALLY_FILLED and CANCELED may overlap."
    )

    veto_reasons = Counter(
        str(row["reason_code"])
        for row in portfolio_rows
        if row["verdict"] == "VETO"
    )
    portfolio = {
        "decisions": len(portfolio_rows),
        "approved": sum(row["verdict"] == "APPROVE" for row in portfolio_rows),
        "vetoed": sum(row["verdict"] == "VETO" for row in portfolio_rows),
        "veto_reasons": dict(sorted(veto_reasons.items())),
    }

    scheduling_groups: dict[float, Counter[str]] = defaultdict(Counter)
    for row in scheduling_rows:
        scheduling_groups[float(row["reference_notional"])][str(row["verdict"])] += 1
    scheduling = []
    for notional, counts in sorted(scheduling_groups.items()):
        total = sum(counts.values())
        scheduling.append({
            "reference_notional": notional,
            "total": total,
            "verdicts": {
                verdict: _rate(counts[verdict], total)
                for verdict in SCHEDULING_VERDICTS
            },
        })

    latest = _latest_observations(observations)
    plan_by_id = {str(row["id"]): row for row in plans}
    open_trades = []
    closed_trades = []
    for trade_id, plan in sorted(plan_by_id.items(), key=lambda item: (item[1]["opened_at"], item[0])):
        observation = latest.get(trade_id)
        item = {
            "trade_id": trade_id,
            "symbol": plan["symbol"],
            "side": plan["side"],
            "entry_price": plan["entry_price"],
            "stop_loss": plan["stop_loss"],
            "take_profit": plan["take_profit"],
            "opened_at": plan["opened_at"],
            "last_observed_at": observation["observed_at"] if observation else None,
            "outcome": observation["outcome"] if observation else "OPEN",
            "mfe_r": observation["mfe_r"] if observation else 0.0,
            "mae_r": observation["mae_r"] if observation else 0.0,
            "net_r": observation["net_r"] if observation else None,
        }
        if observation and observation["outcome"] != "OPEN":
            closed_trades.append(item)
        else:
            open_trades.append(item)
    closed_trades.sort(key=lambda item: (item["last_observed_at"], item["trade_id"]))
    trade_performance = _performance(
        item["net_r"] for item in closed_trades if item["net_r"] is not None
    )

    evaluations_by_symbol: dict[str, list[tuple[datetime, str]]] = defaultdict(list)
    for row in strategy_evaluations:
        if row["timeframe"] == "1h":
            available_at = str(row["available_at"])
            evaluations_by_symbol[str(row["symbol"])].append(
                (_utc(available_at), available_at)
            )
    lifecycle_rows = []
    for trade in open_trades:
        opened_at = _utc(str(trade["opened_at"]))
        eligible = [
            value
            for value in evaluations_by_symbol[str(trade["symbol"])]
            if value[0] > opened_at
        ]
        latest_eligible_pair = max(eligible, default=None)
        latest_eligible = (
            latest_eligible_pair[1] if latest_eligible_pair is not None else None
        )
        latest_observed = trade["last_observed_at"]
        if latest_eligible is None:
            status = "WAITING_FIRST_ELIGIBLE_CLOSED_BAR"
        elif latest_observed is not None and _utc(latest_observed) >= _utc(
            latest_eligible
        ):
            status = "CURRENT"
        else:
            status = "OVERDUE_OBSERVATION"
        lifecycle_rows.append({
            "trade_id": trade["trade_id"],
            "symbol": trade["symbol"],
            "opened_at": trade["opened_at"],
            "latest_eligible_closed_bar_at": latest_eligible,
            "latest_observed_at": latest_observed,
            "status": status,
        })
    lifecycle_counts = Counter(row["status"] for row in lifecycle_rows)
    overdue_lifecycle_count = lifecycle_counts["OVERDUE_OBSERVATION"]
    if overdue_lifecycle_count:
        lifecycle_status = "ATTENTION_REQUIRED"
    elif not lifecycle_rows:
        lifecycle_status = "NO_OPEN_TRADES"
    elif lifecycle_counts["WAITING_FIRST_ELIGIBLE_CLOSED_BAR"]:
        lifecycle_status = "CURRENT_WITH_NEW_TRADES_WAITING_FIRST_BAR"
    else:
        lifecycle_status = "CURRENT"
    lifecycle_health = {
        "status": lifecycle_status,
        "open_trade_count": len(lifecycle_rows),
        "current_count": lifecycle_counts["CURRENT"],
        "waiting_first_bar_count": lifecycle_counts[
            "WAITING_FIRST_ELIGIBLE_CLOSED_BAR"
        ],
        "overdue_count": overdue_lifecycle_count,
        "trades": lifecycle_rows,
        "changes_strategy_decisions": False,
        "real_order_submission": False,
    }

    stress_groups: dict[tuple[float, int], list[dict[str, Any]]] = defaultdict(list)
    for row in stress_rows:
        stress_groups[(float(row["reference_notional"]), int(row["multiplier"]))].append(row)
    cost_stress = []
    for (notional, multiplier), group in sorted(stress_groups.items()):
        complete = [row for row in group if row["status"] == "COMPLETE" and row["net_r"] is not None]
        incomplete = [row for row in group if row["status"] != "COMPLETE"]
        cost_stress.append({
            "reference_notional": notional,
            "multiplier": multiplier,
            "complete_count": len(complete),
            "incomplete_visible_fill_count": len(incomplete),
            "performance": _performance(row["net_r"] for row in complete),
        })

    plan_confirmation_ids = {str(row["confirmation_signal_id"]) for row in plans}
    portfolio_trade_ids = {str(row["trade_id"]) for row in portfolio_rows}
    paper_trade_ids = {str(row["trade_id"]) for row in paper_rows}
    scheduling_trade_ids = {str(row["trade_id"]) for row in scheduling_rows}
    actionable_ids = stage_ids["ACTIONABLE"]
    gap_status_counts = Counter(str(row["status"]) for row in gap_rows)
    unresolved_gap_rows = [
        row for row in gap_rows if row["status"] != "FULLY_RECOVERED"
    ]
    issues = {
        "CONFIRMATION_WITHOUT_QUOTE": len(live_confirmation_ids - quote_ids),
        "CONFIRMATION_QUALITY_UNKNOWN": len(unknown_confirmation_ids),
        "QUOTE_WITHOUT_L1": len(quote_ids - l1_ids),
        "QUOTE_WITHOUT_DEPTH": len(quote_ids - depth_ids),
        "ACTIONABLE_WITHOUT_PLAN": len(actionable_ids - plan_confirmation_ids),
        "PLAN_WITHOUT_PORTFOLIO_DECISION": sum(
            str(row["id"]) not in portfolio_trade_ids for row in plans
        ),
        "PLAN_WITHOUT_PAPER_ORDER": sum(
            str(row["id"]) not in paper_trade_ids for row in plans
        ),
        "PLAN_WITHOUT_SCHEDULING_DECISION": sum(
            str(row["id"]) not in scheduling_trade_ids for row in plans
        ),
        "UNRESOLVED_COLLECTOR_DATA_GAP": len(unresolved_gap_rows),
        "UNRECOVERED_CLOSED_BARS": sum(
            int(row["expected_bars"]) - int(row["recovered_bars"])
            for row in unresolved_gap_rows
        ),
        "OPEN_TRADE_OBSERVATION_OVERDUE": overdue_lifecycle_count,
    }
    issues = {key: value for key, value in issues.items() if value}

    quote_capture = _rate(
        len(live_confirmation_ids & quote_ids), confirmation_count
    )
    checkpoints = {
        "operational_confirmation_target": 30,
        "confirmations": confirmation_count,
        "confirmation_progress": min(confirmation_count / 30, 1.0),
        "minimum_quote_capture_rate": 0.9,
        "quote_capture_rate": quote_capture["rate"],
        "operational_ready": (
            confirmation_count >= 30
            and quote_capture["rate"] is not None
            and quote_capture["rate"] >= 0.9
        ),
        "edge_closed_trade_target": 50,
        "closed_trades": len(closed_trades),
        "edge_sample_progress": min(len(closed_trades) / 50, 1.0),
        "edge_sample_ready": len(closed_trades) >= 50,
    }

    timestamps = []
    timestamp_fields = (
        (events, "decision_time"),
        (quotes, "evaluated_at"),
        (plans, "opened_at"),
        (observations, "observed_at"),
        (l1_rows, "captured_at"),
        (depth_rows, "captured_at"),
        (paper_rows, "event_at"),
        (portfolio_rows, "decision_at"),
        (scheduling_rows, "decision_at"),
        (stress_rows, "observed_at"),
        (gap_rows, "detected_at"),
        (strategy_evaluations, "available_at"),
    )
    for rows, field in timestamp_fields:
        timestamps.extend(str(row[field]) for row in rows if row.get(field))

    return {
        "schema_version": 3,
        "mode": "OBSERVATION_ONLY",
        "data_as_of": max(timestamps) if timestamps else None,
        "sample_warning": (
            "Small or empty samples are descriptive only and do not establish edge, "
            "profitability, probability, or production readiness."
        ),
        "funnel": {stage: len(stage_ids[stage]) for stage in LIFECYCLE_STAGES},
        "confirmation_quality": {
            "LIVE": len(live_confirmation_ids),
            "RECOVERED": len(recovered_confirmation_ids),
            "UNKNOWN": len(unknown_confirmation_ids),
            "definition": (
                "Only LIVE confirmations enter capture rates and the operational gate; "
                "RECOVERED confirmations remain visible but never expect a live quote."
            ),
        },
        "capture": {
            "quote": quote_capture,
            "l1": _rate(len(live_confirmation_ids & l1_ids), confirmation_count),
            "depth": _rate(len(live_confirmation_ids & depth_ids), confirmation_count),
            "eligibility": "LIVE_CONFIRMATIONS_ONLY",
        },
        "paper": paper_lifecycle,
        "portfolio": portfolio,
        "scheduling": scheduling,
        "trades": {
            "open_count": len(open_trades),
            "closed_count": len(closed_trades),
            "open": open_trades,
            "closed": closed_trades,
            "performance": trade_performance,
        },
        "lifecycle_health": lifecycle_health,
        "cost_stress": cost_stress,
        "data_quality": {
            "issue_count": sum(issues.values()),
            "issues": issues,
            "gap_summary": {
                "total_recorded": len(gap_rows),
                "by_status": dict(sorted(gap_status_counts.items())),
                "unresolved": len(unresolved_gap_rows),
            },
            "collection_gaps": gap_rows,
        },
        "checkpoints": checkpoints,
    }
