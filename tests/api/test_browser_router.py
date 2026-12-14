"""Unit tests for ZYRAX FastAPI browser router and WebSocket."""

from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from zyrax.api.app import create_app


def test_browser_lifecycle_and_ws():
    app = create_app()
    fake_monitor = MagicMock()
    fake_monitor.is_running = False
    fake_monitor.cdp_endpoint = "http://127.0.0.1:9222"
    fake_monitor.port = 9222
    fake_monitor.get_current_url.return_value = None
    fake_monitor.get_latest_frame.return_value = None

    def _start():
        fake_monitor.is_running = True
        fake_monitor.get_current_url.return_value = "https://example.com"
        fake_monitor.get_latest_frame.return_value = b"\xff\xd8\xff\xe0FAKE_JPEG"
        return True

    def _stop():
        fake_monitor.is_running = False
        fake_monitor.get_latest_frame.return_value = None

    fake_monitor.start_browser.side_effect = _start
    fake_monitor.stop_browser.side_effect = _stop

    with TestClient(app) as tc:
        app.state.browser_monitor = fake_monitor

        r = tc.get("/browser/status")
        assert r.status_code == 200
        assert r.json()["running"] is False

        r1 = tc.post("/browser/start")
        assert r1.status_code == 200
        assert r1.json()["status"] == "started"

        # Duplicate start
        r2 = tc.post("/browser/start")
        assert r2.status_code == 200
        assert r2.json()["status"] == "already_running"

        # WebSocket receives status JSON + binary JPEG frame
        with tc.websocket_connect("/ws/browser") as ws:
            status_msg = ws.receive_json()
            assert status_msg["type"] == "status"
            assert status_msg["running"] is True
            frame_bytes = ws.receive_bytes()
            assert frame_bytes.startswith(b"\xff\xd8\xff")

        r_stop = tc.post("/browser/stop")
        assert r_stop.status_code == 200
        assert r_stop.json()["running"] is False
