"""Mock text client for ZYRAX Core + Pi RPC integration testing.

A scriptable text client that drives ZYRAX Core (Coordinator/Session) and
Pi through its native RPC mode. Used to exercise the Migration 2B execution
boundary before Pipecat integration in Migration 2C.

The client never implements reasoning, tool selection, or model management --
it only submits text prompts and observes Pi's streaming/lifecycle events.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from zyrax.core import Coordinator, Session


class MockTextClient:
    """Thin text client over ZYRAX Core."""

    def __init__(
        self,
        cli_path: str,
        cwd: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        self.coordinator = Coordinator(
            cli_path=cli_path,
            cwd=cwd,
            provider=provider,
            model=model,
        )
        self.sessions: Dict[str, Session] = {}

    def create_session(self, session_id: Optional[str] = None, start_timeout: float = 20.0) -> Session:
        session = self.coordinator.create_session(
            session_id=session_id, start_timeout=start_timeout
        )
        self.sessions[session.session_id] = session
        return session

    def get_session(self, session_id: str) -> Optional[Session]:
        return self.coordinator.get_session(session_id)

    def submit(
        self,
        session_id: str,
        message: str,
        input_channel: str = "text",
        timeout: float = 120.0,
    ) -> Dict[str, Any]:
        session = self.sessions.get(session_id) or self.coordinator.get_session(session_id)
        if session is None:
            return {
                "session_id": session_id,
                "status": "error",
                "error": f"session {session_id} not found",
                "input_channel": input_channel,
            }
        return session.submit_request(
            message=message,
            input_channel=input_channel,
            timeout=timeout,
        )

    def abort(self, session_id: str, timeout: float = 30.0) -> Dict[str, Any]:
        session = self.sessions.get(session_id) or self.coordinator.get_session(session_id)
        if session is None:
            return {"session_id": session_id, "status": "error", "error": "session not found"}
        return session.abort_request(timeout=timeout)

    def close_session(self, session_id: str, timeout: float = 10.0) -> bool:
        session = self.sessions.pop(session_id, None) or self.coordinator.get_session(session_id)
        if session is None:
            return False
        return self.coordinator.close_session(session_id, timeout=timeout)

    def close_all(self, timeout: float = 10.0) -> None:
        self.coordinator.close_all(timeout=timeout)
        self.sessions.clear()

    def list_sessions(self) -> Dict[str, str]:
        return self.coordinator.list_sessions()


def print_result(label: str, result: Dict[str, Any]) -> None:
    print(f"[{label}] status={result.get('status')}")
    if result.get("final_text"):
        print(f"       final_text={result['final_text']!r}")
    if result.get("error"):
        print(f"       error={result['error']!r}")
    if result.get("disposition"):
        print(f"       disposition={result['disposition']}")
    if result.get("busy") is False and result.get("status") == "busy":
        print(f"       busy={result['status']}")
    events = result.get("events") or []
    etypes = [e.get("type") for e in events]
    if etypes:
        print(f"       events={etypes}")


def demo(cli_path: str, cwd: str, provider: str, model: str) -> None:
    client = MockTextClient(cli_path=cli_path, cwd=cwd, provider=provider, model=model)
    try:
        session = client.create_session("demo-session")
        print_result("session_create", {"status": "created", "session_id": session.session_id})

        res = client.submit("demo-session", "Say exactly: DEMO-ONE.", timeout=60.0)
        print_result("prompt_1", res)

        res = client.submit("demo-session", "Say exactly: DEMO-TWO.", timeout=60.0)
        print_result("prompt_2", res)

        print("sessions:", client.list_sessions())
    finally:
        client.close_all()


if __name__ == "__main__":
    import sys

    CLI = r"D:\zyrax\node_modules\@earendil-works\pi-coding-agent\dist\bundle\cli.js"
    demo(cli_path=CLI, cwd=r"D:\zyrax", provider="google", model="gemini-2.5-flash")
