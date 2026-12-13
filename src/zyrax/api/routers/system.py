"""System & runtime telemetry router for ZYRAX FastAPI gateway.

Reuses the Windows hardware/OS collection logic from Legacy Jarvis
(ctypes, shutil.disk_usage, platform, nvidia-smi, wmic) and pairs it with
ZYRAX's Coordinator for live Pi Agent Runtime state.
"""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends

from zyrax.api.dependencies import get_coordinator
from zyrax.core.coordinator import Coordinator

router = APIRouter(prefix="/system", tags=["system"])


class _MemStatus(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def _collect_hardware_and_os() -> Dict[str, Any]:
    # RAM via Win32 GlobalMemoryStatusEx (reused from Legacy Jarvis)
    ram_total_gb: Optional[float] = None
    ram_avail_gb: Optional[float] = None
    ram_used_gb: Optional[float] = None
    ram_percent: Optional[int] = None
    try:
        ms = _MemStatus(dwLength=ctypes.sizeof(_MemStatus))
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            ram_total_gb = round(ms.ullTotalPhys / (1024 ** 3), 2)
            ram_avail_gb = round(ms.ullAvailPhys / (1024 ** 3), 2)
            ram_used_gb = round(ram_total_gb - ram_avail_gb, 2)
            ram_percent = int(ms.dwMemoryLoad)
    except Exception:
        pass

    # Workspace disk usage (reused from Legacy Jarvis)
    drive = os.path.splitdrive(os.getcwd())[0] or "D:"
    disk_total_gb: Optional[float] = None
    disk_used_gb: Optional[float] = None
    disk_avail_gb: Optional[float] = None
    disk_percent: Optional[float] = None
    try:
        du = shutil.disk_usage(f"{drive}\\")
        disk_total_gb = round(du.total / (1024 ** 3), 1)
        disk_used_gb = round(du.used / (1024 ** 3), 1)
        disk_avail_gb = round(du.free / (1024 ** 3), 1)
        disk_percent = round((du.used / du.total) * 100, 1) if du.total else None
    except Exception:
        pass

    # System uptime via GetTickCount64 (reused from Legacy Jarvis)
    uptime: Optional[str] = None
    try:
        up_sec = int(ctypes.windll.kernel32.GetTickCount64() // 1000)
        up_d, rem = divmod(up_sec, 86400)
        up_h, rem = divmod(rem, 3600)
        up_m = rem // 60
        uptime = f"{up_d}d {up_h}h {up_m}m"
    except Exception:
        pass

    # GPU via nvidia-smi (reused from Legacy Jarvis, extended with name & driver)
    gpu_percent: Optional[int] = None
    gpu_used_gb: Optional[float] = None
    gpu_total_gb: Optional[float] = None
    gpu_temp_c: Optional[int] = None
    gpu_name: Optional[str] = None
    gpu_driver: Optional[str] = None
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu,name,driver_version",
                "--format=csv,noheader,nounits",
            ],
            timeout=1.5,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            p = [x.strip() for x in out.splitlines()[0].split(",")]
            gpu_percent = int(float(p[0]))
            gpu_used_gb = round(float(p[1]) / 1024, 2)
            gpu_total_gb = round(float(p[2]) / 1024, 2)
            gpu_temp_c = int(float(p[3]))
            gpu_name = p[4] if len(p) > 4 and p[4] else None
            gpu_driver = p[5] if len(p) > 5 and p[5] else None
    except Exception:
        pass

    # CPU load via wmic (reused from Legacy Jarvis)
    cpu_percent: Optional[int] = None
    try:
        w = subprocess.check_output(
            ["wmic", "cpu", "get", "loadpercentage", "/value"],
            timeout=1.5,
            text=True,
            stderr=subprocess.DEVNULL,
        )
        for line in w.splitlines():
            if "LoadPercentage=" in line:
                val = line.split("=", 1)[1].strip()
                if val.isdigit():
                    cpu_percent = int(val)
                break
    except Exception:
        pass

    cpu_threads = os.cpu_count()

    return {
        "computer": {
            "cpu_percent": cpu_percent,
            "cpu_cores": None,
            "cpu_threads": cpu_threads,
            "ram_used_gb": ram_used_gb,
            "ram_available_gb": ram_avail_gb,
            "ram_total_gb": ram_total_gb,
            "ram_percent": ram_percent,
            "gpu_percent": gpu_percent,
            "gpu_mem_used_gb": gpu_used_gb,
            "gpu_mem_total_gb": gpu_total_gb,
            "gpu_temp_c": gpu_temp_c,
            "gpu_name": gpu_name,
            "gpu_driver": gpu_driver,
            "disk_used_gb": disk_used_gb,
            "disk_total_gb": disk_total_gb,
            "disk_available_gb": disk_avail_gb,
            "disk_percent": disk_percent,
            "uptime": uptime,
        },
        "os": {
            "name": platform.system() or None,
            "version": f"{platform.system()} {platform.release()}".strip() or None,
            "kernel": platform.version() or None,
            "arch": platform.machine() or None,
            "hostname": socket.gethostname() or None,
            "python": sys.version.split()[0],
        },
    }


@router.get("/status")
def system_status(coordinator: Coordinator = Depends(get_coordinator)) -> Dict[str, Any]:
    """Return real Windows hardware/OS telemetry and live ZYRAX Pi runtime state."""
    hw_os = _collect_hardware_and_os()
    sessions = coordinator.list_sessions()
    active_count = len(sessions)
    executing_count = sum(1 for st in sessions.values() if st == "executing")

    pi_processes = 0
    for sid in sessions:
        sess = coordinator.get_session(sid)
        if sess is not None and sess.client.is_running:
            pi_processes += 1

    services: List[Dict[str, Any]] = [
        {
            "id": "fastapi-gateway",
            "name": "FastAPI Gateway",
            "status": "online",
            "detail": f"Active sessions: {active_count}",
        },
        {
            "id": "pi-runtime",
            "name": "Pi Coding Agent Runtime",
            "status": "online" if pi_processes > 0 else "idle",
            "detail": (
                f"{pi_processes} live subprocess(es), {executing_count} executing"
                if pi_processes > 0
                else "No active Pi subprocesses"
            ),
        },
        {
            "id": "pipecat-voice",
            "name": "Pipecat Audio Pipeline",
            "status": "unavailable",
            "detail": "Voice integration deferred",
        },
        {
            "id": "whisper-stt",
            "name": "Whisper STT Engine",
            "status": "unavailable",
            "detail": "Voice integration deferred",
        },
        {
            "id": "piper-tts",
            "name": "Piper Neural TTS Daemon",
            "status": "unavailable",
            "detail": "Voice integration deferred",
        },
    ]

    return {
        "computer": hw_os["computer"],
        "os": hw_os["os"],
        "jarvis": {
            "status": "running",
            "active_sessions": active_count,
            "executing_sessions": executing_count,
            "pi_processes": pi_processes,
            "memory_mb": None,
        },
        "services": services,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
