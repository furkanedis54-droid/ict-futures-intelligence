"""Observation-only long-run process and data-flow telemetry.

The evaluator is deliberately independent from supervisor restart decisions.
A local process cannot prove host-wide availability, so an absent off-host
observer remains an explicit limitation rather than a healthy assertion.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import os
from pathlib import Path
import sys
from typing import Any, Mapping


TELEMETRY_SCHEMA_VERSION = 1


@dataclass(frozen=True, slots=True)
class ExtendedSoakPolicy:
    process_rss_warning_bytes: int
    process_handle_warning_count: int
    stream_stale_after_seconds: int
    clock_offset_warning_seconds: float
    off_host_dead_man_configured: bool

    def __post_init__(self) -> None:
        if min(
            self.process_rss_warning_bytes,
            self.process_handle_warning_count,
            self.stream_stale_after_seconds,
        ) <= 0:
            raise ValueError("extended-soak integer thresholds must be positive")
        if self.clock_offset_warning_seconds <= 0:
            raise ValueError("clock offset threshold must be positive")


def load_extended_soak_policy(payload: Mapping[str, Any]) -> ExtendedSoakPolicy:
    if payload.get("enabled") is not True:
        raise ValueError("extended_soak_telemetry.enabled must be true")
    return ExtendedSoakPolicy(
        process_rss_warning_bytes=int(payload["process_rss_warning_bytes"]),
        process_handle_warning_count=int(payload["process_handle_warning_count"]),
        stream_stale_after_seconds=int(payload["stream_stale_after_seconds"]),
        clock_offset_warning_seconds=float(payload["clock_offset_warning_seconds"]),
        off_host_dead_man_configured=bool(
            payload.get("off_host_dead_man_configured", False)
        ),
    )


def _windows_process_metrics(pid: int) -> dict[str, Any]:
    import ctypes
    from ctypes import wintypes

    process_query_limited_information = 0x1000
    process_vm_read = 0x0010
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.GetProcessHandleCount.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),
    ]

    class ProcessMemoryCountersEx(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
            ("PrivateUsage", ctypes.c_size_t),
        ]

    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(ProcessMemoryCountersEx),
        wintypes.DWORD,
    ]
    handle = kernel32.OpenProcess(
        process_query_limited_information | process_vm_read, False, pid
    )
    if not handle:
        raise OSError(ctypes.get_last_error(), "OpenProcess failed")
    try:
        memory = ProcessMemoryCountersEx()
        memory.cb = ctypes.sizeof(memory)
        if not psapi.GetProcessMemoryInfo(
            handle, ctypes.byref(memory), ctypes.sizeof(memory)
        ):
            raise OSError(ctypes.get_last_error(), "GetProcessMemoryInfo failed")
        handle_count = wintypes.DWORD()
        if not kernel32.GetProcessHandleCount(handle, ctypes.byref(handle_count)):
            raise OSError(ctypes.get_last_error(), "GetProcessHandleCount failed")
        return {
            "rss_bytes": int(memory.WorkingSetSize),
            "private_bytes": int(memory.PrivateUsage),
            "handle_count": int(handle_count.value),
            "source": "WINDOWS_PROCESS_API",
        }
    finally:
        kernel32.CloseHandle(handle)


def _linux_process_metrics(pid: int, *, proc_root: Path = Path("/proc")) -> dict[str, Any]:
    status_path = proc_root / str(pid) / "status"
    values: dict[str, int] = {}
    for line in status_path.read_text(encoding="utf-8").splitlines():
        if line.startswith(("VmRSS:", "VmSize:")):
            name, raw = line.split(":", 1)
            values[name] = int(raw.strip().split()[0]) * 1024
    return {
        "rss_bytes": values["VmRSS"],
        "virtual_bytes": values.get("VmSize"),
        "handle_count": len(tuple((proc_root / str(pid) / "fd").iterdir())),
        "source": "LINUX_PROCFS",
    }


def collect_process_metrics(pid: int) -> dict[str, Any]:
    """Best-effort process sample; failure is data, never a supervisor exception."""
    observed_at = datetime.now(timezone.utc).isoformat()
    try:
        if pid <= 0:
            raise ValueError("pid must be positive")
        if os.name == "nt":
            metrics = _windows_process_metrics(pid)
        elif sys.platform.startswith("linux"):
            metrics = _linux_process_metrics(pid)
        else:
            raise OSError(f"unsupported process telemetry platform: {sys.platform}")
        return {
            "status": "AVAILABLE",
            "pid": pid,
            "observed_at": observed_at,
            **metrics,
        }
    except (KeyError, OSError, ValueError) as exc:
        return {
            "status": "UNAVAILABLE",
            "pid": pid,
            "observed_at": observed_at,
            "error": f"{type(exc).__name__}: {str(exc)[:160]}",
        }


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("telemetry timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


def build_extended_soak_telemetry(
    *,
    now: datetime,
    policy: ExtendedSoakPolicy,
    process_metrics: Mapping[str, Any],
    stream_observed_at: Mapping[str, datetime | None],
    request_metrics: Mapping[str, Any] | None = None,
    clock_offset_seconds: float | None = None,
    clock_source: str | None = None,
    clock_observed_at: datetime | None = None,
    clock_uncertainty_seconds: float | None = None,
) -> dict[str, Any]:
    """Evaluate telemetry without changing child, strategy, or order state."""
    now = _utc(now)
    reason_codes: list[str] = []
    process = dict(process_metrics)
    if process.get("status") != "AVAILABLE":
        process_status = "UNAVAILABLE"
        reason_codes.append("PROCESS_METRICS_UNAVAILABLE")
    else:
        rss = int(process.get("rss_bytes", -1))
        handles = int(process.get("handle_count", -1))
        process_status = "WITHIN_LIMIT"
        if rss < 0 or handles < 0:
            process_status = "INVALID"
            reason_codes.append("PROCESS_METRICS_INVALID")
        if rss >= policy.process_rss_warning_bytes:
            process_status = "WARNING"
            reason_codes.append("PROCESS_RSS_WARNING")
        if handles >= policy.process_handle_warning_count:
            process_status = "WARNING"
            reason_codes.append("PROCESS_HANDLE_WARNING")
    process["evaluation"] = process_status

    streams: dict[str, dict[str, Any]] = {}
    for name, observed_at in sorted(stream_observed_at.items()):
        if observed_at is None:
            streams[name] = {
                "status": "UNAVAILABLE",
                "observed_at": None,
                "age_seconds": None,
            }
            reason_codes.append(f"STREAM_UNAVAILABLE:{name}")
            continue
        observed = _utc(observed_at)
        age = max(0.0, (now - observed).total_seconds())
        status = (
            "STALE" if age > policy.stream_stale_after_seconds else "FRESH"
        )
        if status == "STALE":
            reason_codes.append(f"STREAM_STALE:{name}")
        streams[name] = {
            "status": status,
            "observed_at": observed.isoformat(),
            "age_seconds": age,
        }

    if clock_offset_seconds is None:
        clock = {
            "status": "UNAVAILABLE",
            "offset_seconds": None,
            "source": clock_source,
            "observed_at": None,
            "age_seconds": None,
            "uncertainty_seconds": None,
            "effective_absolute_offset_seconds": None,
        }
        reason_codes.append("CLOCK_OFFSET_UNAVAILABLE")
    else:
        offset = float(clock_offset_seconds)
        clock_age = (
            max(0.0, (now - _utc(clock_observed_at)).total_seconds())
            if clock_observed_at is not None
            else None
        )
        uncertainty = max(0.0, float(clock_uncertainty_seconds or 0.0))
        effective_absolute_offset = max(0.0, abs(offset) - uncertainty)
        clock_status = (
            "OUT_OF_BOUNDS"
            if effective_absolute_offset > policy.clock_offset_warning_seconds
            else "STALE"
            if clock_age is not None
            and clock_age > policy.stream_stale_after_seconds
            else "WITHIN_LIMIT"
        )
        if clock_status == "OUT_OF_BOUNDS":
            reason_codes.append("CLOCK_OFFSET_OUT_OF_BOUNDS")
        elif clock_status == "STALE":
            reason_codes.append("CLOCK_OFFSET_STALE")
        clock = {
            "status": clock_status,
            "offset_seconds": offset,
            "source": clock_source,
            "observed_at": (
                _utc(clock_observed_at).isoformat()
                if clock_observed_at is not None
                else None
            ),
            "age_seconds": clock_age,
            "uncertainty_seconds": uncertainty,
            "effective_absolute_offset_seconds": effective_absolute_offset,
        }

    requests = dict(request_metrics or {})
    if request_metrics is None:
        requests["status"] = "UNAVAILABLE"
        reason_codes.append("REQUEST_METRICS_UNAVAILABLE")
    else:
        http_418 = int(requests.get("http_418_count", 0))
        http_429 = int(requests.get("http_429_count", 0))
        terminal_failures = int(requests.get("terminal_failure_count", 0))
        if http_418 > 0:
            requests["status"] = "CIRCUIT_OPEN_OBSERVED"
            reason_codes.append("HTTP_418_OBSERVED")
        elif http_429 > 0 or terminal_failures > 0:
            requests["status"] = "REJECTIONS_OR_FAILURES_OBSERVED"
            if http_429 > 0:
                reason_codes.append("HTTP_429_OBSERVED")
            if terminal_failures > 0:
                reason_codes.append("TERMINAL_REQUEST_FAILURE_OBSERVED")
        else:
            requests["status"] = "NO_REJECTION_OBSERVED"

    dead_man = {
        "status": (
            "OFF_HOST_CONFIGURED"
            if policy.off_host_dead_man_configured
            else "LOCAL_ONLY"
        ),
        "off_host_observer_configured": policy.off_host_dead_man_configured,
        "can_detect_host_wide_outage": policy.off_host_dead_man_configured,
    }
    if not policy.off_host_dead_man_configured:
        reason_codes.append("OFF_HOST_DEAD_MAN_ABSENT")

    warning_prefixes = (
        "PROCESS_RSS_",
        "PROCESS_HANDLE_",
        "STREAM_STALE:",
        "CLOCK_OFFSET_OUT_",
        "HTTP_418_",
        "HTTP_429_",
        "TERMINAL_REQUEST_",
    )
    has_warning = any(code.startswith(warning_prefixes) for code in reason_codes)
    has_gap = bool(reason_codes)
    return {
        "schema_version": TELEMETRY_SCHEMA_VERSION,
        "generated_at": now.isoformat(),
        "status": "WARNING" if has_warning else "INCOMPLETE" if has_gap else "HEALTHY",
        "reason_codes": reason_codes,
        "process": process,
        "streams": streams,
        "clock": clock,
        "requests": requests,
        "dead_man": dead_man,
        "authority": "OBSERVATION_ONLY",
        "changes_strategy_decisions": False,
        "changes_restart_decisions": False,
        "real_order_submission": False,
    }
