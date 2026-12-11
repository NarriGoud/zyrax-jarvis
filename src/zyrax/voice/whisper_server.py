"""Whisper server lifecycle management for the ZYRAX voice gateway.

Starts and stops the whisper-server.exe subprocess on demand, reusing an
already-running instance when one is available. Paths resolve relative to
the ZYRAX project root, not the old Jarvis installation.
"""

import atexit
import os
import subprocess
import sys
import time
from datetime import datetime

import requests

from zyrax.observability import (
    emit_event_sync,
    EV_WHISPER_SERVER_STARTING,
    EV_WHISPER_SERVER_STARTED,
    EV_WHISPER_SERVER_STOPPED,
    EV_WHISPER_SERVER_START_FAILED,
    CATEGORY_HEALTH,
)

_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
)
_WHISPER_DIR = os.path.join(_PROJECT_ROOT, "assets", "whisper")
_WHISPER_SERVER_EXE = os.path.join(_WHISPER_DIR, "whisper-server.exe")
_WHISPER_MODEL = os.path.join(_WHISPER_DIR, "models", "ggml-tiny.en.bin")
_WHISPER_SERVER_HOST = "127.0.0.1"
_WHISPER_SERVER_PORT = "8080"
_WHISPER_SERVER_URL = f"http://{_WHISPER_SERVER_HOST}:{_WHISPER_SERVER_PORT}"
_WHISPER_INFERENCE_URL = f"{_WHISPER_SERVER_URL}/inference"

_whisper_proc: subprocess.Popen | None = None


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def whisper_server_path() -> str:
    return _WHISPER_SERVER_EXE


def whisper_model_path() -> str:
    return _WHISPER_MODEL


def whisper_inference_url() -> str:
    return _WHISPER_INFERENCE_URL


def ensure_whisper_server() -> None:
    """Reuse an already-running Whisper server, or start one and wait until ready."""
    global _whisper_proc

    try:
        requests.get(_WHISPER_SERVER_URL, timeout=1)
        print(f"[{_ts()}] WHISPER SERVER READY (reusing existing instance)", flush=True)
        return
    except requests.exceptions.RequestException:
        pass

    print(f"[{_ts()}] WHISPER SERVER STARTING", flush=True)
    emit_event_sync(
        EV_WHISPER_SERVER_STARTING,
        component="zyrax.voice.whisper_server",
        message="Whisper server starting",
        category=CATEGORY_HEALTH,
    )
    try:
        _whisper_proc = subprocess.Popen(
            [
                _WHISPER_SERVER_EXE,
                "-m", _WHISPER_MODEL,
                "--host", _WHISPER_SERVER_HOST,
                "--port", _WHISPER_SERVER_PORT,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as e:
        print(f"[{_ts()}] WHISPER SERVER ERROR: Failed to launch {_WHISPER_SERVER_EXE}: {e}", flush=True)
        sys.exit(1)

    for _ in range(30):
        if _whisper_proc.poll() is not None:
            print(
                f"[{_ts()}] WHISPER SERVER ERROR: Process exited prematurely (code {_whisper_proc.returncode}).",
                flush=True,
            )
            _whisper_proc = None
            sys.exit(1)
        try:
            requests.get(_WHISPER_SERVER_URL, timeout=1)
            print(f"[{_ts()}] WHISPER SERVER READY", flush=True)
            emit_event_sync(
                EV_WHISPER_SERVER_STARTED,
                component="zyrax.voice.whisper_server",
                message="Whisper server started",
                category=CATEGORY_HEALTH,
            )
            return
        except requests.exceptions.RequestException:
            time.sleep(0.5)

    print(f"[{_ts()}] WHISPER SERVER ERROR: Timed out waiting for {_WHISPER_SERVER_URL}.", flush=True)
    emit_event_sync(
        EV_WHISPER_SERVER_START_FAILED,
        component="zyrax.voice.whisper_server",
        message="Whisper server start failed: timeout",
        category=CATEGORY_HEALTH,
        level="ERROR",
    )
    stop_whisper_server()
    sys.exit(1)


def stop_whisper_server() -> None:
    """Terminate only the Whisper subprocess launched by this script."""
    global _whisper_proc
    if _whisper_proc is not None:
        print(f"[{_ts()}] Stopping Whisper server...", flush=True)
        _whisper_proc.terminate()
        _whisper_proc = None
        emit_event_sync(
            EV_WHISPER_SERVER_STOPPED,
            component="zyrax.voice.whisper_server",
            message="Whisper server stopped",
            category=CATEGORY_HEALTH,
        )


atexit.register(stop_whisper_server)
