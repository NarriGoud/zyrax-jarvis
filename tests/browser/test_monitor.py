"""Focused unit tests for ZYRAX BrowserMonitor (Phase 1)."""

from __future__ import annotations

import base64
import json
from unittest.mock import patch

from zyrax.browser.monitor import BrowserMonitor, find_browser_executable


def test_monitor_configuration_defaults():
    m = BrowserMonitor()
    assert m.port == 9222
    assert m.cdp_endpoint == "http://127.0.0.1:9222"
    assert m.is_running is False

    m2 = BrowserMonitor(port=9333, max_width=800, max_height=600, quality=50)
    assert m2.port == 9333
    assert m2.cdp_endpoint == "http://127.0.0.1:9333"
    assert m2.max_width == 800


def test_executable_discovery_missing():
    with patch("zyrax.browser.monitor.os.path.exists", return_value=False), patch(
        "zyrax.browser.monitor.shutil.which", return_value=None
    ):
        assert find_browser_executable() is None


def test_startup_failure_when_no_executable(tmp_path):
    m = BrowserMonitor(port=9299, profile_dir=str(tmp_path / "prof"))
    with patch("zyrax.browser.monitor.find_browser_executable", return_value=None), patch.object(
        m, "probe", return_value=False
    ):
        assert m.start_browser(timeout=0.5) is False
        assert m.is_running is False


def test_cdp_frame_decoding_ack_and_navigation():
    events = []
    m = BrowserMonitor(on_event=events.append)
    sent = []

    raw_jpeg = b"\xff\xd8\xff\xe0TEST_JPEG"
    b64 = base64.b64encode(raw_jpeg).decode("ascii")
    frame_msg = json.dumps({
        "method": "Page.screencastFrame",
        "params": {"data": b64, "sessionId": 42},
    })
    m._handle_cdp_message("tab-1", frame_msg, send_fn=sent.append)

    assert m.get_latest_frame("tab-1") == raw_jpeg
    assert m.get_latest_frame() == raw_jpeg
    assert len(sent) == 1
    ack = json.loads(sent[0])
    assert ack["method"] == "Page.screencastFrameAck"
    assert ack["params"]["sessionId"] == 42

    nav_msg = json.dumps({
        "method": "Page.frameNavigated",
        "params": {"frame": {"url": "https://example.com"}},
    })
    m._handle_cdp_message("tab-1", nav_msg)
    assert m.get_current_url("tab-1") == "https://example.com"
    assert any(e["type"] == "browser.navigation" and e["url"] == "https://example.com" for e in events)

    m.stop_browser()
    assert m.get_latest_frame("tab-1") is None
    assert m.get_current_url("tab-1") is None
