"""Tests for ZYRAX FastAPI gateway (Phase 4)."""

from __future__ import annotations

import json
import threading
from typing import Any, Callable, Dict, List
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from zyrax.api.app import create_app


class _FakePiClient:
    def __init__(self, provider: str = "google", model: str = "gemini-2.5-flash") -> None:
        self.provider = provider
        self.model = model
        self._callbacks: List[Callable[[Dict[str, Any]], None]] = []
        self._lock = threading.Lock()
        self.is_running = True

    def on_event(self, cb: Callable[[Dict[str, Any]], None]):
        with self._lock:
            self._callbacks.append(cb)

        def _unsub():
            with self._lock:
                if cb in self._callbacks:
                    self._callbacks.remove(cb)

        return _unsub

    def emit(self, record: Dict[str, Any]) -> None:
        with self._lock:
            cbs = list(self._callbacks)
        for cb in cbs:
            cb(record)


class _FakeSession:
    def __init__(self, session_id: str) -> None:
        self.session_id = session_id
        self.state = "idle"
        self.client = _FakePiClient()
        self._executing = False
        self.aborted_called = False

    def is_executing(self) -> bool:
        return self._executing

    def is_idle(self) -> bool:
        return not self._executing and self.state == "idle"

    def submit_request(self, prompt: str, input_channel: str = "text") -> Dict[str, Any]:
        self._executing = True
        try:
            self.client.emit(
                {
                    "type": "message_update",
                    "assistantMessageEvent": {"type": "thinking_delta", "delta": "Let me think..."},
                }
            )
            self.client.emit(
                {
                    "type": "tool_execution_start",
                    "toolCallId": "tc-1",
                    "toolName": "read_file",
                    "args": {"path": "README.md"},
                }
            )
            self.client.emit(
                {
                    "type": "tool_execution_end",
                    "toolCallId": "tc-1",
                    "toolName": "read_file",
                    "result": "ok",
                    "isError": False,
                }
            )
            self.client.emit(
                {
                    "type": "message_update",
                    "assistantMessageEvent": {"type": "text_delta", "delta": f"Echo: {prompt}"},
                }
            )
            self.client.emit({"type": "agent_settled", "aborted": False})
            return {"status": "completed", "final_text": f"Echo: {prompt}"}
        finally:
            self._executing = False

    def abort_request(self) -> Dict[str, Any]:
        self.aborted_called = True
        return {"aborted": True}

    def close(self, timeout: float = 10.0) -> None:
        self.state = "closed"


@pytest.fixture()
def client():
    app = create_app()
    fake_sessions: Dict[str, _FakeSession] = {}

    coord = MagicMock()
    coord.list_sessions.side_effect = lambda: {
        sid: ("executing" if s.is_executing() else "idle") for sid, s in fake_sessions.items()
    }

    def _create_session(session_id=None, provider=None, model=None, start=True):
        sid = session_id or f"session-{len(fake_sessions) + 1}"
        if sid in fake_sessions:
            raise ValueError(f"session {sid} already exists")
        s = _FakeSession(sid)
        fake_sessions[sid] = s
        return s

    coord.create_session.side_effect = _create_session
    coord.get_session.side_effect = lambda sid: fake_sessions.get(sid)
    coord.close_session.side_effect = lambda sid: fake_sessions.pop(sid, None) is not None

    app.state.coordinator = coord
    with TestClient(app) as tc:
        # Override lifespan-created coordinator with our test double
        app.state.coordinator = coord
        yield tc, fake_sessions


def test_health_endpoint(client):
    tc, _ = client
    res = tc.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["runtime"] == "pi"


def test_session_lifecycle(client):
    tc, fake_sessions = client
    res = tc.post("/sessions", json={"session_id": "s-1"})
    assert res.status_code == 201
    assert res.json()["session_id"] == "s-1"
    assert "s-1" in fake_sessions

    res = tc.get("/sessions")
    assert res.status_code == 200
    assert res.json()["sessions"]["s-1"] == "idle"

    res = tc.delete("/sessions/s-1")
    assert res.status_code == 200
    assert "s-1" not in fake_sessions


def test_agent_run_sse_stream(client):
    tc, _ = client
    tc.post("/sessions", json={"session_id": "s-stream"})

    events = []
    with tc.stream(
        "POST",
        "/api/agent/run",
        json={"sessionId": "s-stream", "prompt": "hello"},
    ) as res:
        assert res.status_code == 200
        for line in res.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))

    types = [e["type"] for e in events]
    assert "thinking_delta" in types
    assert "tool_call" in types
    assert "text_delta" in types
    assert "done" in types
    text_ev = next(e for e in events if e["type"] == "text_delta")
    assert text_ev["text"] == "Echo: hello"


def test_agent_abort_and_approve(client):
    tc, fake_sessions = client
    tc.post("/sessions", json={"session_id": "s-abort"})

    res = tc.post("/api/agent/abort", json={"sessionId": "s-abort"})
    assert res.status_code == 200
    assert res.json()["status"] == "idle"
    assert fake_sessions["s-abort"].aborted_called is False

    res = tc.post(
        "/api/agent/approve",
        json={"sessionId": "s-abort", "approvalId": "a-1", "approved": True},
    )
    assert res.status_code == 501
