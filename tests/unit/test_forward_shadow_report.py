from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest

from adapters.database import SQLiteTradeJournal
from adapters.web_api import create_app


STATIC = Path(__file__).resolve().parents[2] / "src" / "web" / "static"
T0 = "2026-09-19T10:00:00+00:00"


def _insert_fixture(journal: SQLiteTradeJournal) -> None:
    connection = journal.connection
    events = [
        ("e1", "b1", "BTCUSDT", "ARMED", None, T0, "p1", "BUY", T0, 100, 99, 102, 2, None, None, None, 1),
        ("e2", "b2", "ETHUSDT", "ARMED", None, T0, "p1", "SELL", T0, 200, 202, 196, 2, None, None, None, 1),
        ("e3", "b1", "BTCUSDT", "CONFIRMED", None, T0, "p1", "BUY", T0, 100, 99, 102, 2, "c1", 100, 2, 1),
        ("e4", "b2", "ETHUSDT", "CONFIRMED", None, T0, "p1", "SELL", T0, 200, 202, 196, 2, "c2", 200, 2, 1),
        ("e5", "b2", "ETHUSDT", "EXPIRED", "TTL", T0, "p1", "SELL", T0, 200, 202, 196, 2, None, None, None, 1),
    ]
    connection.executemany(
        """INSERT INTO htf_shadow_events (
            id, base_signal_id, symbol, event_type, reason_code, decision_time,
            policy_version, side, base_created_at, base_entry, stop_loss,
            take_profit, base_rr, confirmed_signal_id, confirmed_entry,
            confirmed_rr, shadow
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        events,
    )
    connection.execute("UPDATE htf_shadow_events SET collection_quality='LIVE'")
    connection.execute(
        "INSERT INTO htf_shadow_quote_assessments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("q1", "b1", "c1", "BTCUSDT", "ACTIONABLE", "MARKET_ENTRY_ACTIONABLE", T0, T0, 100, 100.1, 0.1, 1.9, 10, 5, "p1", 1),
    )
    connection.execute(
        "INSERT INTO htf_l1_execution_snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("l1", "c1", "BTCUSDT", "BINANCE_USD_M_FUTURES", T0, T0, T0, 100, 2, 100.1, 2, 100.05, 0.1, 9.995, 100.02, 100.01, 0.0001, T0, "p1", 1, 1),
    )
    connection.execute(
        "INSERT INTO htf_depth_execution_snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("d1", "c1", "BTCUSDT", "BINANCE_USD_M_FUTURES", T0, T0, T0, 1, "[]", "[]", 20, "p1", 1, 1),
    )
    plans = [
        ("t1", "b1", "c1", "BTCUSDT", "BUY", 100, 99, 102, "2026-09-19T10:01:00+00:00", 0.0004, "p1", 1),
        ("t2", "b2", "c2", "ETHUSDT", "SELL", 200, 202, 196, "2026-09-19T10:02:00+00:00", 0.0004, "p1", 1),
        ("t3", "b3", "c3", "BNBUSDT", "BUY", 300, 297, 306, "2026-09-19T10:03:00+00:00", 0.0004, "p1", 1),
    ]
    connection.executemany(
        "INSERT INTO htf_shadow_trade_plans VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        plans,
    )
    observations = [
        ("o1", "t1", "2026-09-19T11:00:00+00:00", "TAKE_PROFIT", 2.1, 0.2, 1.1, 0.1, 1.0, 1),
        ("o2", "t2", "2026-09-19T12:00:00+00:00", "STOP_LOSS", 0.3, 1.0, -1.0, 0.1, -0.5, 1),
    ]
    connection.executemany(
        "INSERT INTO htf_shadow_trade_observations VALUES (?,?,?,?,?,?,?,?,?,?)",
        observations,
    )
    paper = [
        ("p11", "order1", 0, "t1", "c1", "BTCUSDT", "BUY", 10000, 100, 0, None, "NEW", "ORDER_ACCEPTED", T0, 1, "p1", 1),
        ("p12", "order1", 1, "t1", "c1", "BTCUSDT", "BUY", 10000, 100, 100, 100.1, "FILLED", "FULL_VISIBLE_FILL", T0, 1, "p1", 1),
        ("p21", "order2", 0, "t2", "c2", "ETHUSDT", "SELL", 10000, 50, 0, None, "NEW", "ORDER_ACCEPTED", T0, 1, "p1", 1),
        ("p22", "order2", 1, "t2", "c2", "ETHUSDT", "SELL", 10000, 50, 25, 200, "PARTIALLY_FILLED", "PARTIAL_VISIBLE_FILL", T0, 1, "p1", 1),
        ("p23", "order2", 2, "t2", "c2", "ETHUSDT", "SELL", 10000, 50, 25, 200, "CANCELED", "REMAINDER_CANCELED_IOC", T0, 1, "p1", 1),
    ]
    connection.executemany(
        "INSERT INTO paper_order_events VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        paper,
    )
    portfolio = [
        ("r1", "t1", "BTCUSDT", "BUY", "CRYPTO_BETA", T0, "APPROVE", "WITHIN_LIMITS", 1, 0, 0, 0, 0, 3, 2, 2, 1, "p1", 1),
        ("r2", "t2", "ETHUSDT", "SELL", "CRYPTO_BETA", T0, "VETO", "TOTAL_OPEN_RISK_LIMIT", 1, 3, 1, 2, 0, 3, 2, 2, 1, "p1", 1),
    ]
    connection.executemany(
        "INSERT INTO portfolio_risk_decisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        portfolio,
    )
    scheduling = [
        ("s1", "t1", "c1", "BTCUSDT", "BUY", 10000, T0, "DIRECT_MARKET", "DIRECT_COST_WITHIN_LIMITS", 1, 1, 1, 1, 2, 3, 5, "p1", 1),
        ("s2", "t2", "c2", "ETHUSDT", "SELL", 10000, T0, "TWAP_CANDIDATE", "MULTI_LEVEL_BOOK_WALK", 1, 3, 4, 3, 2, 3, 5, "p1", 1),
    ]
    connection.executemany(
        "INSERT INTO execution_scheduling_decisions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        scheduling,
    )
    stress = [
        ("cs1", "t1", "2026-09-19T11:00:00+00:00", 10000, 1, "COMPLETE", 1, 0, 1, 0.1, 0.05, 0.05, 0, 0.8, "p1", 1),
        ("cs2", "t2", "2026-09-19T12:00:00+00:00", 10000, 1, "COMPLETE", 1, 0, -0.2, 0.1, 0.05, 0.05, 0, -0.4, "p1", 1),
        ("cs3", "t2", "2026-09-19T12:00:00+00:00", 10000, 2, "PARTIAL_VISIBLE_FILL", 0.5, 0, -0.2, 0.2, 0.1, None, 0, None, "p1", 1),
        ("cs4", "t1", "2026-09-19T11:00:00+00:00", 100000, 1, "COMPLETE", 1, 0, 1, 0.1, 0.05, 0.05, 0, 0.8, "p1", 1),
    ]
    connection.executemany(
        "INSERT INTO htf_cost_stress_results VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        stress,
    )
    connection.commit()


def test_empty_forward_report_is_honest_and_deterministic() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        report = journal.forward_shadow_report()
        assert report == journal.forward_shadow_report()
        assert report["mode"] == "OBSERVATION_ONLY"
        assert report["data_as_of"] is None
        assert report["capture"]["quote"] == {
            "numerator": 0,
            "denominator": 0,
            "rate": None,
        }
        assert report["trades"]["performance"]["net_expectancy_r"] is None
        assert report["checkpoints"]["operational_ready"] is False
    finally:
        journal.close()


def test_forward_report_uses_explicit_denominators_and_chronological_returns() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        _insert_fixture(journal)
        report = journal.forward_shadow_report()

        assert report["funnel"] == {
            "ARMED": 2,
            "CONFIRMED": 2,
            "ACTIONABLE": 1,
            "MISSED": 0,
            "INVALIDATED": 0,
            "EXPIRED": 1,
        }
        assert report["capture"]["quote"] == {
            "numerator": 1,
            "denominator": 2,
            "rate": 0.5,
        }
        assert report["capture"]["l1"]["rate"] == 0.5
        assert report["capture"]["depth"]["rate"] == 0.5
        assert report["paper"]["FILLED"]["rate"] == 0.5
        assert report["paper"]["PARTIALLY_FILLED"]["rate"] == 0.5
        assert report["paper"]["CANCELED"]["rate"] == 0.5
        assert report["portfolio"]["veto_reasons"] == {"TOTAL_OPEN_RISK_LIMIT": 1}
        assert report["scheduling"][0]["verdicts"]["DIRECT_MARKET"]["rate"] == 0.5

        performance = report["trades"]["performance"]
        assert report["trades"]["open_count"] == 1
        assert report["trades"]["closed_count"] == 2
        assert performance["net_expectancy_r"] == pytest.approx(0.25)
        assert performance["profit_factor"] == pytest.approx(2.0)
        assert performance["max_drawdown_r"] == pytest.approx(0.5)
        assert report["data_quality"]["issues"]["CONFIRMATION_WITHOUT_QUOTE"] == 1
        assert report["data_quality"]["issues"]["PLAN_WITHOUT_PAPER_ORDER"] == 1
        assert report["checkpoints"]["confirmation_progress"] == pytest.approx(2 / 30)
        assert report["checkpoints"]["edge_sample_progress"] == pytest.approx(2 / 50)
    finally:
        journal.close()


def test_cost_stress_never_mixes_notional_or_incomplete_visible_fills() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        _insert_fixture(journal)
        groups = {
            (row["reference_notional"], row["multiplier"]): row
            for row in journal.forward_shadow_report()["cost_stress"]
        }

        ten_k_1x = groups[(10000.0, 1)]
        assert ten_k_1x["complete_count"] == 2
        assert ten_k_1x["performance"]["net_expectancy_r"] == pytest.approx(0.2)
        assert ten_k_1x["performance"]["profit_factor"] == pytest.approx(2.0)
        assert groups[(10000.0, 2)]["complete_count"] == 0
        assert groups[(10000.0, 2)]["incomplete_visible_fill_count"] == 1
        assert groups[(10000.0, 2)]["performance"]["net_expectancy_r"] is None
        assert groups[(100000.0, 1)]["complete_count"] == 1
    finally:
        journal.close()


def test_recovered_confirmation_is_visible_but_not_a_live_capture_failure() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        journal.connection.execute(
            """INSERT INTO htf_shadow_events (
                id, base_signal_id, symbol, event_type, reason_code,
                decision_time, policy_version, side, base_created_at,
                base_entry, stop_loss, take_profit, base_rr,
                confirmed_signal_id, confirmed_entry, confirmed_rr,
                collection_quality, shadow
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                "recovered-confirmation", "base-1", "DOTUSDT", "CONFIRMED",
                "CONFIRMED", T0, "p1", "BUY", T0, 1.0, 0.9, 1.2, 2.0,
                "confirmation-1", 1.01, 1.9, "RECOVERED", 1,
            ),
        )
        journal.connection.commit()

        report = journal.forward_shadow_report()

        assert report["schema_version"] == 3
        assert report["funnel"]["CONFIRMED"] == 1
        assert report["confirmation_quality"] == {
            "LIVE": 0,
            "RECOVERED": 1,
            "UNKNOWN": 0,
            "definition": (
                "Only LIVE confirmations enter capture rates and the operational gate; "
                "RECOVERED confirmations remain visible but never expect a live quote."
            ),
        }
        assert report["capture"]["quote"] == {
            "numerator": 0,
            "denominator": 0,
            "rate": None,
        }
        assert "CONFIRMATION_WITHOUT_QUOTE" not in report["data_quality"]["issues"]
        assert report["checkpoints"]["confirmations"] == 0
        assert journal.htf_shadow_reconciliation_issues() == []
    finally:
        journal.close()


def test_recovered_gap_remains_auditable_without_counting_as_active_issue() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        journal.connection.executemany(
            "INSERT INTO collector_data_gaps VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    "recovered", "BTCUSDT", "1h", T0, T0, T0,
                    2, 2, "FULLY_RECOVERED", "gap-v1", 1,
                ),
                (
                    "partial", "ETHUSDT", "1h", T0, T0, T0,
                    3, 1, "PARTIALLY_RECOVERED", "gap-v1", 1,
                ),
            ],
        )
        journal.connection.commit()

        quality = journal.forward_shadow_report()["data_quality"]

        assert quality["gap_summary"] == {
            "total_recorded": 2,
            "by_status": {"FULLY_RECOVERED": 1, "PARTIALLY_RECOVERED": 1},
            "unresolved": 1,
        }
        assert quality["issues"]["UNRESOLVED_COLLECTOR_DATA_GAP"] == 1
        assert quality["issues"]["UNRECOVERED_CLOSED_BARS"] == 2
        assert quality["issue_count"] == 3
    finally:
        journal.close()


def test_open_trade_lifecycle_detects_and_clears_overdue_observation() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        _insert_fixture(journal)
        available_at = "2026-09-19T11:00:00+00:00"
        journal.connection.execute(
            """INSERT INTO htf_strategy_evaluations VALUES (
                ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
            )""",
            (
                "eval-bnb-11", "cohort", "BNBUSDT", "1h", available_at,
                available_at, available_at, "LIVE", "PREFILTER_NO_NEW_FVG",
                "LATEST_FVG_PREFILTER_CLEAR", 0, 0, 0, None,
                "strategy-v1", "evaluation-v1", 1, 1,
            ),
        )
        journal.connection.commit()

        overdue = journal.forward_shadow_report()

        assert overdue["lifecycle_health"]["status"] == "ATTENTION_REQUIRED"
        assert overdue["lifecycle_health"]["overdue_count"] == 1
        assert overdue["data_quality"]["issues"][
            "OPEN_TRADE_OBSERVATION_OVERDUE"
        ] == 1
        row = overdue["lifecycle_health"]["trades"][0]
        assert row["trade_id"] == "t3"
        assert row["latest_eligible_closed_bar_at"] == available_at
        assert row["latest_observed_at"] is None

        journal.connection.execute(
            "INSERT INTO htf_shadow_trade_observations VALUES (?,?,?,?,?,?,?,?,?,?)",
            ("o3", "t3", available_at, "OPEN", 0.2, 0.1, None, None, None, 1),
        )
        journal.connection.commit()

        current = journal.forward_shadow_report()
        assert current["lifecycle_health"]["status"] == "CURRENT"
        assert current["lifecycle_health"]["current_count"] == 1
        assert current["lifecycle_health"]["overdue_count"] == 0
        assert "OPEN_TRADE_OBSERVATION_OVERDUE" not in current["data_quality"][
            "issues"
        ]
    finally:
        journal.close()


def test_forward_dashboard_contains_all_observational_sections() -> None:
    html = (STATIC / "forward.html").read_text(encoding="utf-8")
    script = (STATIC / "forward.js").read_text(encoding="utf-8")

    for element_id in (
        "funnel",
        "capture",
        "paper",
        "portfolio",
        "scheduling",
        "trades",
        "checkpoints",
        "cost-stress",
        "quality",
        "sealed-launch",
        "derivatives-readiness",
        "derivative-data-maturity",
        "reliable-altcoins",
        "live-readiness-path",
    ):
        assert f'id="{element_id}"' in html
    assert "/api/forward-shadow" in script
    assert "OBSERVATION ONLY" in html
    assert "confirmation_quality" in script
    assert "CONFIRMED RECOVERED" in script
    assert "sealed_launch" in script
    assert "blocker_codes" in script
    assert "Annotation / emir" in script
    assert "derivatives_readiness" in script
    assert "derivative_data_maturity" in script
    assert "Bağımsız rejim önizlemesi" in script
    assert "Otomatik refresh" in script
    assert "live_readiness" in script
    assert "lifecycle_health" in script
    assert "continuity_backlog_trend" in script
    assert "Continuity backlog trend" in script
    assert "Prefix / LIVE / funding Δ" in script
    assert "Post-reset LIVE trend" in script
    assert "LIVE pace reconciliation" in script
    assert "Tahmini 24h LIVE sınırı" in script
    assert "reliable_altcoins" in script
    assert "scan_position_diagnostics" in script
    assert "Execution scan rotation" in script
    assert "Tahmini 24h sınırı" in script
    assert "soak.span_progress" in script
    assert "Sıradaki execution bucket" in script
    assert "hard_completion_deadline_at" in script
    assert "bucket_stability_diagnostics" in script
    assert "Son fillability geçişi" in script
    assert "Provisional fillability kalıcılığı" in script
    assert "Execution gate mümkün / imkânsız" in script
    assert "Execution failure bütçesi" in script
    assert "census.reason_counts" in script
    assert "Census blocker" in script
    assert "liquidity_pass_day_projection" in script
    assert "Pass-day possible / impossible" in script
    assert "universe_stability" in script
    assert "Appeared / disappeared / bucket churn" in script
    assert "calendar_coverage" in script
    assert "Calendar observed / span / missing" in script
    assert "RECOVERED paneller LIVE" in html
    assert "Gap geçmişi" in script
    assert "çözülmemiş" in script


def test_forward_routes_serve_page_and_read_only_report_without_http_client() -> None:
    journal = SQLiteTradeJournal(":memory:")
    try:
        app = create_app(SimpleNamespace(journal=journal))
        routes = {route.path: route for route in app.routes if hasattr(route, "endpoint")}

        page = asyncio.run(routes["/forward"].endpoint())
        report = asyncio.run(routes["/api/forward-shadow"].endpoint())

        assert page.status_code == 200
        assert b"Forward Shadow Raporu" in page.body
        assert report["mode"] == "OBSERVATION_ONLY"
        assert report["schema_version"] == 3
        assert report["sealed_launch"]["annotation_authorized"] is False
        assert report["sealed_launch"]["order_authority"] is False
        assert report["sealed_launch"]["changes_trading_decisions"] is False
        assert report["derivatives_readiness"]["annotation_authorized"] is False
        assert report["derivatives_readiness"]["order_authority"] is False
        assert (
            report["derivatives_readiness"]["changes_trading_decisions"]
            is False
        )
        assert report["derivative_data_maturity"]["annotation_authorized"] is False
        assert report["derivative_data_maturity"]["order_authority"] is False
        assert (
            report["derivative_data_maturity"]["changes_trading_decisions"]
            is False
        )
        assert report["reliable_altcoins"]["real_order_submission"] is False
        assert report["reliable_altcoins"]["changes_strategy_decisions"] is False
        assert report["live_readiness"]["live_order_authorized"] is False
        assert report["live_readiness"]["automatic_promotion"] is False
    finally:
        journal.close()


def test_web_lifespan_starts_and_cancels_runner_exactly_once() -> None:
    events: list[str] = []

    class Runner:
        async def run(self) -> None:
            events.append("started")
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                events.append("cancelled")
                raise

    async def exercise() -> None:
        app = create_app(Runner())
        async with app.router.lifespan_context(app):
            await asyncio.sleep(0)
            assert events == ["started"]
        assert events == ["started", "cancelled"]

    asyncio.run(exercise())


def test_web_lifespan_without_runner_is_a_noop() -> None:
    async def exercise() -> None:
        app = create_app()
        async with app.router.lifespan_context(app):
            await asyncio.sleep(0)

    asyncio.run(exercise())
