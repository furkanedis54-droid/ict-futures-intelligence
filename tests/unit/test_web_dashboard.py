from pathlib import Path

from adapters.web_api import _empty_metrics


STATIC = Path(__file__).resolve().parents[2] / "src" / "web" / "static"


def test_empty_dashboard_metrics_do_not_claim_historical_performance() -> None:
    metrics = _empty_metrics()

    assert metrics["total_trades"] == 0
    assert metrics["win_rate"] is None
    assert metrics["profit_factor"] is None
    assert metrics["net_profit"] is None


def test_dashboard_contains_risk_calculator_audit_log_and_logo() -> None:
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    script = (STATIC / "app.js").read_text(encoding="utf-8")

    assert "id=\"risk-calculator\"" in html
    assert "id=\"scanner-logs\"" in html
    assert "assets/ict-kings-logo.png" in html
    assert "Math.abs(entry - stop)" in script
    assert "signal.display_symbol || signal.symbol" in script
    assert "item.display_symbol || item.symbol" in script
    assert (STATIC / "assets" / "ict-kings-logo.png").is_file()
