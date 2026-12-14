"""Local Chromium/CDP monitor and screencast source for ZYRAX.

Adapted from Legacy Jarvis's BrowserMonitor (jarvis_browser.py) with zero
legacy Jarvis dependencies. Owns an isolated Chromium instance on a
configurable CDP port (default 9222), captures continuous viewport frames via
Page.startScreencast, and tracks top-level navigation URLs.
"""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.request
from typing import Any, Callable, Dict, List, Optional

from loguru import logger
import websocket

_HERE = os.path.abspath(__file__)
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_DEFAULT_PROFILE_DIR = os.path.join(_PROJECT_ROOT, "data", "browser_profile")


def find_browser_executable() -> Optional[str]:
    """Locate a Chromium-based browser executable on Windows."""
    candidates = [
        os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%LocalAppData%\Google\Chrome\Application\chrome.exe"),
        os.path.expandvars(r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"),
        os.path.expandvars(r"%LocalAppData%\BraveSoftware\Brave-Browser\Application\brave.exe"),
    ]
    for path in candidates:
        if path and os.path.exists(path):
            return path
    for name in ("chrome", "msedge", "chromium", "chromium-browser", "google-chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


class BrowserMonitor:
    """Owns an isolated Chromium instance and streams its CDP screencast frames."""

    def __init__(
        self,
        *,
        port: int = 9222,
        profile_dir: Optional[str] = None,
        max_width: int = 1280,
        max_height: int = 720,
        quality: int = 62,
        headless: bool = True,
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        self.port = int(port)
        self.profile_dir = profile_dir or _DEFAULT_PROFILE_DIR
        self.max_width = int(max_width)
        self.max_height = int(max_height)
        self.quality = int(quality)
        self.headless = bool(headless)
        self._on_event = on_event

        self._base = f"http://127.0.0.1:{self.port}"
        self._proc: Optional[subprocess.Popen] = None
        self._stop = threading.Event()
        self._poll_thread: Optional[threading.Thread] = None
        self._frame_lock = threading.Lock()
        self._frames: Dict[str, bytes] = {}
        self._urls: Dict[str, str] = {}
        self._active_target_id: Optional[str] = None
        self._screencasts: Dict[str, websocket.WebSocketApp] = {}

    @property
    def cdp_endpoint(self) -> str:
        return self._base

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _emit(self, event: Dict[str, Any]) -> None:
        if self._on_event:
            try:
                self._on_event(event)
            except Exception:
                logger.debug("BrowserMonitor event callback error", exc_info=True)

    def _get_json(self, path: str, timeout: float = 1.0) -> Any:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(f"{self._base}{path}", method="GET")
        with opener.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def probe(self) -> bool:
        try:
            self._get_json("/json/version", timeout=0.8)
            return True
        except Exception:
            return False

    def start_browser(self, timeout: float = 10.0) -> bool:
        """Launch isolated Chromium with CDP enabled and start target polling."""
        if self.probe():
            self._ensure_poll_thread()
            return True

        exe = find_browser_executable()
        if not exe:
            logger.warning("No Chromium/Edge/Chrome executable found")
            return False

        os.makedirs(self.profile_dir, exist_ok=True)
        args = [
            exe,
            f"--remote-debugging-port={self.port}",
            f"--user-data-dir={self.profile_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
        ]
        if self.headless:
            args.append("--headless=new")
        args.append("about:blank")

        try:
            self._proc = subprocess.Popen(
                args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except Exception as exc:
            logger.error(f"Failed to launch browser: {exc}")
            self._proc = None
            return False

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._proc.poll() is not None:
                logger.warning(f"Browser exited prematurely (code={self._proc.returncode})")
                self._proc = None
                return False
            if self.probe():
                self._ensure_poll_thread()
                self._emit({"type": "browser.started", "port": self.port})
                return True
            time.sleep(0.2)

        logger.warning(f"Isolated Chromium did not expose CDP on {self._base}")
        self.stop_browser()
        return False

    def stop_browser(self) -> None:
        """Close screencast WebSockets, stop polling, and terminate Chromium."""
        self._stop.set()
        for target_id, sock in list(self._screencasts.items()):
            try:
                sock.close()
            except Exception:
                pass
            self._screencasts.pop(target_id, None)

        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=2.0)
        self._poll_thread = None

        if self._proc is not None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=3.0)
            except Exception:
                try:
                    self._proc.kill()
                except Exception:
                    pass
            self._proc = None

        with self._frame_lock:
            self._frames.clear()
            self._urls.clear()
            self._active_target_id = None
        self._emit({"type": "browser.stopped"})

    def _ensure_poll_thread(self) -> None:
        self._stop.clear()
        if self._poll_thread is None or not self._poll_thread.is_alive():
            self._poll_thread = threading.Thread(
                target=self._poll_targets,
                name="zyrax-browser-cdp-poll",
                daemon=True,
            )
            self._poll_thread.start()

    def _poll_targets(self) -> None:
        while not self._stop.is_set():
            try:
                targets = self._get_json("/json/list", timeout=1.0)
                if isinstance(targets, list):
                    page_targets = [t for t in targets if t.get("type") == "page"]
                    live_ids = {t.get("id") for t in page_targets if t.get("id")}
                    for tid in list(self._screencasts.keys()):
                        if tid not in live_ids:
                            try:
                                self._screencasts[tid].close()
                            except Exception:
                                pass
                            self._screencasts.pop(tid, None)
                    for t in page_targets:
                        tid = t.get("id")
                        ws_url = t.get("webSocketDebuggerUrl")
                        if tid and ws_url and tid not in self._screencasts:
                            self._attach_screencast(tid, ws_url, t.get("url"))
            except Exception:
                pass
            self._stop.wait(1.0)

    def _attach_screencast(self, target_id: str, ws_url: str, initial_url: Optional[str] = None) -> None:
        if initial_url:
            with self._frame_lock:
                self._urls[target_id] = initial_url
                self._active_target_id = target_id

        def on_open(ws):
            ws.send(json.dumps({"id": 1, "method": "Page.enable"}))
            ws.send(json.dumps({
                "id": 2,
                "method": "Page.startScreencast",
                "params": {
                    "format": "jpeg",
                    "quality": self.quality,
                    "maxWidth": self.max_width,
                    "maxHeight": self.max_height,
                    "everyNthFrame": 1,
                },
            }))

        def on_message(ws, message):
            self._handle_cdp_message(target_id, message, send_fn=ws.send)

        def on_close(ws, *args):
            self._screencasts.pop(target_id, None)

        sock = websocket.WebSocketApp(
            ws_url,
            on_open=on_open,
            on_message=on_message,
            on_close=on_close,
        )
        self._screencasts[target_id] = sock
        threading.Thread(
            target=lambda: sock.run_forever(http_proxy_host=""),
            name=f"zyrax-cdp-{target_id[:8]}",
            daemon=True,
        ).start()

    def _handle_cdp_message(
        self,
        target_id: str,
        message: str,
        send_fn: Optional[Callable[[str], Any]] = None,
    ) -> None:
        try:
            payload = json.loads(message)
        except Exception:
            return
        method = payload.get("method")
        params = payload.get("params") or {}

        if method == "Page.screencastFrame":
            frame_b64 = params.get("data")
            if frame_b64:
                decoded = base64.b64decode(frame_b64)
                with self._frame_lock:
                    self._frames[target_id] = decoded
                    self._active_target_id = target_id
                self._emit({"type": "browser.frame", "target_id": target_id, "bytes": len(decoded)})
            session_id = params.get("sessionId")
            if session_id is not None and send_fn is not None:
                send_fn(json.dumps({
                    "id": 4,
                    "method": "Page.screencastFrameAck",
                    "params": {"sessionId": session_id},
                }))
        elif method == "Page.frameNavigated":
            frame = params.get("frame") or {}
            if not frame.get("parentId"):
                url = frame.get("url")
                if url:
                    with self._frame_lock:
                        self._urls[target_id] = url
                        self._active_target_id = target_id
                    self._emit({"type": "browser.navigation", "target_id": target_id, "url": url})

    def get_latest_frame(self, target_id: Optional[str] = None) -> Optional[bytes]:
        with self._frame_lock:
            tid = target_id or self._active_target_id
            if not tid:
                return None
            return self._frames.get(tid)

    def get_current_url(self, target_id: Optional[str] = None) -> Optional[str]:
        with self._frame_lock:
            tid = target_id or self._active_target_id
            if not tid:
                return None
            return self._urls.get(tid)
