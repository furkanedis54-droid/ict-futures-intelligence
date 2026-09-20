from copy import deepcopy
import sqlite3

from scripts.run_forward_stratified_attribution import evaluate


MANIFEST = {
    "experiment_id": "EXP-0034",
    "registered_at": "2026-09-20T21:54:17Z",
    "metadata_policy_version": "exp0033-forward-strategy-metadata-v1",
    "named_playbooks": ["TREND_CONTINUATION", "HTF_LIQUIDITY_REVERSAL"],
    "contrasts": [
        {
            "id": "DAILY_VALUE_LOCATION", "field": "daily_value_location",
            "selected": ["ALIGNED"], "complement": ["MISALIGNED"],
            "excluded": ["UNAVAILABLE"],
        },
        {
            "id": "FVG_MIDDLE_BODY", "field": "fvg_body_band",
            "selected": ["HIGH"], "complement": ["LOW", "MODERATE"],
            "excluded": ["UNAVAILABLE"],
        },
        {
            "id": "CONFIRMATION_1H_RELATIVE_VOLUME",
            "field": "confirmation_1h_band", "selected": ["ELEVATED"],
            "complement": ["BELOW_CONTEXT", "TYPICAL"],
            "excluded": ["UNAVAILABLE"],
        },
    ],
    "readiness": {
        "minimum_closed_forward_trades": 8,
        "minimum_metadata_coverage": 0.95,
        "minimum_closed_per_named_playbook": 4,
        "minimum_closed_per_contrast_arm": 2,
        "minimum_symbols_per_contrast_arm": 2,
        "maximum_single_symbol_fraction": 0.5,
        "minimum_trades_per_chronological_half": 1,
    },
}


def database() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript("""
        CREATE TABLE htf_shadow_trade_plans (
            id TEXT, confirmation_signal_id TEXT, symbol TEXT, opened_at TEXT
        );
        CREATE TABLE htf_shadow_trade_observations (
            id TEXT, trade_id TEXT, observed_at TEXT, outcome TEXT, net_r REAL
        );
        CREATE TABLE htf_strategy_metadata (
            confirmation_signal_id TEXT, observed_at TEXT, quality TEXT,
            policy_version TEXT, playbook_family TEXT,
            daily_value_location TEXT, fvg_body_band TEXT,
            confirmation_1h_band TEXT
        );
    """)
    return connection


def populate(connection: sqlite3.Connection, *, omit_last_metadata: bool = False) -> None:
    timestamp = "2026-09-20T22:00:00+00:00"
    families = ("TREND_CONTINUATION", "HTF_LIQUIDITY_REVERSAL")
    index = 0
    for family in families:
        for selected in (True, True, False, False):
            trade_id = f"trade-{index}"
            confirmation_id = f"confirmation-{index}"
            symbol = f"S{index}USDT"
            net_r = 1.0 if selected else -0.25
            connection.execute(
                "INSERT INTO htf_shadow_trade_plans VALUES (?,?,?,?)",
                (trade_id, confirmation_id, symbol, timestamp),
            )
            connection.execute(
                "INSERT INTO htf_shadow_trade_observations VALUES (?,?,?,?,?)",
                (f"observation-{index}", trade_id, timestamp, "TAKE_PROFIT", net_r),
            )
            if not (omit_last_metadata and index == 7):
                connection.execute(
                    "INSERT INTO htf_strategy_metadata VALUES (?,?,?,?,?,?,?,?)",
                    (
                        confirmation_id, timestamp, "LIVE",
                        "exp0033-forward-strategy-metadata-v1", family,
                        "ALIGNED" if selected else "MISALIGNED",
                        "HIGH" if selected else "MODERATE",
                        "ELEVATED" if selected else "TYPICAL",
                    ),
                )
            index += 1


def test_empty_sample_waits_and_hides_all_deltas() -> None:
    connection = database()
    try:
        report = evaluate(
            connection, deepcopy(MANIFEST), core_symbols=set(), extension_symbols=set()
        )
        assert report["status"] == "COLLECTING_FORWARD_STRATIFIED_EVIDENCE"
        assert report["closed_forward_trades"] == 0
        assert report["promotion_authorized"] is False
        for playbook in report["playbooks"].values():
            for contrast in playbook["contrasts"].values():
                assert contrast["descriptive_delta"] is None
    finally:
        connection.close()


def test_ready_sample_keeps_playbooks_separate_and_opens_only_review() -> None:
    connection = database()
    try:
        populate(connection)
        core = {f"S{index}USDT" for index in range(4)}
        extension = {f"S{index}USDT" for index in range(4, 8)}
        report = evaluate(
            connection, deepcopy(MANIFEST),
            core_symbols=core, extension_symbols=extension,
        )

        assert report["status"] == "READY_FOR_DESCRIPTIVE_STRATIFIED_REVIEW"
        assert report["metadata_coverage"] == 1.0
        assert report["ready_contrasts"] == 6
        assert all(report["checks"].values())
        assert set(report["playbooks"]) == {
            "TREND_CONTINUATION", "HTF_LIQUIDITY_REVERSAL"
        }
        for playbook in report["playbooks"].values():
            assert playbook["performance"]["count"] == 4
            assert all(
                item["descriptive_delta"]["expectancy_r"] == 1.25
                for item in playbook["contrasts"].values()
            )
        assert report["feature_nomination_authorized"] is False
        assert report["promotion_authorized"] is False
    finally:
        connection.close()


def test_incomplete_metadata_blocks_readiness_without_dropping_closed_denominator() -> None:
    connection = database()
    try:
        populate(connection, omit_last_metadata=True)
        all_symbols = {f"S{index}USDT" for index in range(8)}
        report = evaluate(
            connection, deepcopy(MANIFEST),
            core_symbols=all_symbols, extension_symbols=set(),
        )
        assert report["closed_forward_trades"] == 8
        assert report["metadata_attributed_closed_trades"] == 7
        assert report["metadata_coverage"] == 0.875
        assert report["checks"]["minimum_metadata_coverage"] is False
        assert report["status"] == "COLLECTING_FORWARD_STRATIFIED_EVIDENCE"
    finally:
        connection.close()
