from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SYSTEMD = ROOT / "deploy" / "systemd"


def _read(name: str) -> str:
    return (SYSTEMD / name).read_text(encoding="utf-8")


def test_long_running_units_are_fail_closed_and_kill_children() -> None:
    expected = {
        "ict-forward-shadow.service": "run_shadow_supervisor.py",
        "ict-derivatives-sidecar.service": "run_derivatives_sidecar_supervisor.py",
    }
    for name, runner in expected.items():
        unit = _read(name)
        assert "User=ictshadow" in unit
        assert "WorkingDirectory=/opt/ict-futures-intelligence" in unit
        assert runner in unit
        assert "Restart=always" in unit
        assert "KillMode=control-group" in unit
        assert "NoNewPrivileges=true" in unit
        assert "ProtectSystem=strict" in unit
        assert (
            "ReadWritePaths=/opt/ict-futures-intelligence/data "
            "/opt/ict-futures-intelligence/artifacts"
        ) in unit
        assert "paper" not in unit.lower()
        assert "live-order" not in unit.lower()


def test_observability_is_oneshot_on_a_six_hour_persistent_timer() -> None:
    service = _read("ict-derivative-observability.service")
    timer = _read("ict-derivative-observability.timer")
    assert "Type=oneshot" in service
    assert "run_derivative_research_observability_refresh.py" in service
    assert "OnUnitActiveSec=6h" in timer
    assert "Persistent=true" in timer
    assert "Unit=ict-derivative-observability.service" in timer


def test_units_require_network_and_time_sync_and_never_embed_secrets() -> None:
    for path in sorted(SYSTEMD.glob("*.service")):
        unit = path.read_text(encoding="utf-8")
        assert "network-online.target" in unit
        assert "time-sync.target" in unit
        assert "API_KEY" not in unit
        assert "API_SECRET" not in unit
        assert "EnvironmentFile=" not in unit
