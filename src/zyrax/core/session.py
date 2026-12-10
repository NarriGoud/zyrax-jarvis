"""ZYRAX Core session over a Pi RPC subprocess.

Each Session owns exactly one ``pi --mode rpc --no-session`` subprocess and its
own RPC communication state. Only one execution may be active per session;
overlapping requests receive an explicit busy response.

The Session is a thin coordinator: it forwards prompts to Pi, collects Pi's
streaming and lifecycle events, and reports them to the caller. Pi owns all
agent reasoning, tool selection/execution, MCP, and model management.
"""

from __future__ import annotations

import threading
import uuid
from typing import Any, Callable, Dict, List, Optional

from zyrax.core.pi_client import PiRpcClient, PiRpcError
from zyrax.utils.logger import get_logger

RequestResult = Dict[str, Any]


class SessionBusyError(RuntimeError):
    """Raised when a request is submitted to a busy session."""


class Session:
    """One ZYRAX session backed by one Pi RPC subprocess."""

    IDLE = "idle"
    EXECUTING = "executing"
    SETTLING = "settling"
    CLOSED = "closed"
    FAILED = "failed"

    def __init__(
        self,
        session_id: str,
        cli_path: str,
        cwd: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        component: str = "zyrax.core.session",
    ) -> None:
        self.session_id = session_id
        self.client = PiRpcClient(
            cli_path=cli_path,
            cwd=cwd,
            provider=provider,
            model=model,
            component=component,
            session_id=session_id,
        )
        self.state = self.IDLE
        self._state_lock = threading.Lock()
        self._execution_id: Optional[str] = None
        self._request_id: Optional[str] = None
        self.logger = get_logger(
            component=component,
            session_id=session_id,
        )
        self._collector: Optional["_EventCollector"] = None

    # ---------------------------------------------------------------- lifecycle
    def start(self, timeout: float = 15.0) -> None:
        self.client.start(timeout=timeout)
        self.logger.info(
            "session_started",
            data={"event_type": "session_started", "provider": self.client.provider, "model": self.client.model},
        )

    def is_idle(self) -> bool:
        with self._state_lock:
            return self.state == self.IDLE

    def is_executing(self) -> bool:
        with self._state_lock:
            return self.state in (self.EXECUTING, self.SETTLING)

    def close(self, timeout: float = 10.0) -> None:
        with self._state_lock:
            if self.state == self.CLOSED:
                return
            self.state = self.CLOSED
        self.client.stop(timeout=timeout)
        self.logger.info("session_closed", data={"event_type": "session_closed"})

    # ------------------------------------------------------------ request flow
    def submit_request(
        self,
        message: str,
        input_channel: str = "text",
        timeout: float = 120.0,
        streaming_behavior: Optional[str] = None,
    ) -> RequestResult:
        """Submit a text prompt and wait for Pi to settle.

        Returns a structured result. Never blocks on logging/disk.
        Rejects with a busy result if the session is already executing.
        """
        request_id = f"req-{uuid.uuid4().hex[:12]}"
        execution_id = f"exec-{uuid.uuid4().hex[:12]}"

        with self._state_lock:
            if self.state != self.IDLE:
                self.logger.warning(
                    "request_rejected_busy",
                    data={
                        "event_type": "request_busy",
                        "request_id": request_id,
                        "execution_id": execution_id,
                        "input_channel": input_channel,
                        "state": self.state,
                    },
                )
                return {
                    "session_id": self.session_id,
                    "request_id": request_id,
                    "execution_id": execution_id,
                    "status": "busy",
                    "error": f"session {self.session_id} is already executing (state={self.state})",
                    "input_channel": input_channel,
                }
            self.state = self.EXECUTING
            self._execution_id = execution_id
            self._request_id = request_id

        self.logger.info(
            "request_submitted",
            data={
                "event_type": "request_submitted",
                "request_id": request_id,
                "execution_id": execution_id,
                "input_channel": input_channel,
                "prompt_length": len(message),
            },
        )

        result: RequestResult = {
            "session_id": self.session_id,
            "request_id": request_id,
            "execution_id": execution_id,
            "status": "error",
            "final_text": "",
            "events": [],
            "error": None,
            "disposition": None,
            "input_channel": input_channel,
        }

        try:
            # Send the prompt and wait for acceptance.
            response = self.client.prompt(
                message,
                streaming_behavior=streaming_behavior,
                timeout=30.0,
            )
            result["disposition"] = (response.get("data") or {}).get("disposition")
            if not response.get("success"):
                result["error"] = response.get("error", "prompt rejected")
                self.logger.error(
                    "prompt_rejected",
                    data={
                        "event_type": "prompt_rejected",
                        "request_id": request_id,
                        "execution_id": execution_id,
                        "error": result["error"],
                    },
                )
                return result

            disposition = result["disposition"]
            if disposition == "handled":
                # No run started; nothing to settle.
                with self._state_lock:
                    self.state = self.IDLE
                    self._execution_id = None
                    self._request_id = None
                result["status"] = "completed"
                self.logger.info(
                    "request_handled",
                    data={
                        "event_type": "request_handled",
                        "request_id": request_id,
                        "execution_id": execution_id,
                    },
                )
                return result

            # Collect streaming/lifecycle events until agent_settled.
            collected = self._collect_until_settled(timeout=timeout)
            result["events"] = collected["events"]
            result["final_text"] = collected["final_text"]

            if collected.get("aborted"):
                result["status"] = "cancelled"
                result["error"] = "execution aborted"
                self.logger.info(
                    "execution_aborted",
                    data={
                        "event_type": "execution_aborted",
                        "request_id": request_id,
                        "execution_id": execution_id,
                    },
                )
            elif collected.get("error"):
                result["status"] = "error"
                result["error"] = collected["error"]
                self.logger.error(
                    "execution_error",
                    data={
                        "event_type": "execution_error",
                        "request_id": request_id,
                        "execution_id": execution_id,
                        "error": result["error"],
                    },
                )
            else:
                result["status"] = "completed"
                self.logger.info(
                    "execution_completed",
                    data={
                        "event_type": "execution_completed",
                        "request_id": request_id,
                        "execution_id": execution_id,
                        "output_length": len(result["final_text"]),
                    },
                )
        except PiRpcError as exc:
            result["error"] = str(exc)
            self.logger.error(
                "request_failed",
                data={
                    "event_type": "request_failed",
                    "request_id": request_id,
                    "execution_id": execution_id,
                    "error": str(exc),
                },
            )
        except Exception as exc:  # pragma: no cover - defensive
            result["error"] = f"unexpected error: {exc!r}"
            self.logger.exception("request_unexpected_error", data={"event_type": "unexpected_error"})
        finally:
            with self._state_lock:
                self.state = self.IDLE
                self._execution_id = None
                self._request_id = None

        return result

    def abort_request(self, timeout: float = 30.0) -> Dict[str, Any]:
        """Cancel the active execution via Pi's native abort command."""
        with self._state_lock:
            if self.state not in (self.EXECUTING, self.SETTLING):
                return {"session_id": self.session_id, "status": "not_executing"}
            self.state = self.SETTLING
            execution_id = self._execution_id
            request_id = self._request_id

        self.logger.info(
            "cancellation_requested",
            data={
                "event_type": "cancellation_requested",
                "request_id": request_id,
                "execution_id": execution_id,
            },
        )
        try:
            response = self.client.abort(timeout=timeout)
            success = bool(response.get("success"))
            # Wait for Pi to actually settle after abort.
            collected = self._collect_until_settled(timeout=timeout)
            with self._state_lock:
                self.state = self.IDLE
                self._execution_id = None
                self._request_id = None
            self.logger.info(
                "cancellation_completed",
                data={
                    "event_type": "cancellation_completed",
                    "request_id": request_id,
                    "execution_id": execution_id,
                    "abort_success": success,
                    "aborted": collected.get("aborted", False),
                },
            )
            return {
                "session_id": self.session_id,
                "request_id": request_id,
                "execution_id": execution_id,
                "status": "cancelled",
                "abort_success": success,
                "aborted": collected.get("aborted", False),
            }
        except PiRpcError as exc:
            with self._state_lock:
                self.state = self.IDLE
                self._execution_id = None
                self._request_id = None
            self.logger.error(
                "cancellation_failed",
                data={
                    "event_type": "cancellation_failed",
                    "request_id": request_id,
                    "execution_id": execution_id,
                    "error": str(exc),
                },
            )
            return {
                "session_id": self.session_id,
                "request_id": request_id,
                "execution_id": execution_id,
                "status": "error",
                "error": str(exc),
            }

    # ------------------------------------------------------------ event collection
    def _collect_until_settled(self, timeout: float) -> Dict[str, Any]:
        collector = _EventCollector()
        self._collector = collector
        unsubscribe = self.client.on_event(collector.on_event)
        try:
            settled = collector.wait(timeout=timeout)
        finally:
            unsubscribe()
            self._collector = None
        return {
            "events": collector.events,
            "final_text": collector.final_text,
            "aborted": collector.aborted,
            "error": collector.error,
            "settled": settled,
        }

    def get_state(self, timeout: float = 15.0) -> Dict[str, Any]:
        return self.client.get_state(timeout=timeout)


class _EventCollector:
    """Accumulates Pi session events during one execution."""

    def __init__(self) -> None:
        self.events: List[Dict[str, Any]] = []
        self.final_text = ""
        self.aborted = False
        self.error: Optional[str] = None
        self._settled = threading.Event()
        self._lock = threading.Lock()

    def on_event(self, record: Dict[str, Any]) -> None:
        rtype = record.get("type")
        with self._lock:
            self.events.append(record)
            if rtype == "agent_settled":
                self.aborted = bool(record.get("aborted", False))
                self._settled.set()
            elif rtype == "message_update":
                self._accumulate_delta(record.get("assistantMessageEvent") or {})
            elif rtype == "tool_execution_end":
                self.error = None  # tool completed
            elif rtype == "extension_error":
                self.error = record.get("error")

    def _accumulate_delta(self, event: Dict[str, Any]) -> None:
        content = event.get("content") or []
        etype = event.get("type")
        if etype == "done":
            # Provider stream completed successfully.
            return
        if etype == "error":
            self.error = (event.get("error") or {}).get("reason") or str(event.get("error"))
            return
        for block in content:
            if isinstance(block, str):
                self.final_text += block
            elif isinstance(block, dict):
                btype = block.get("type")
                if btype == "text_delta":
                    self.final_text += block.get("delta", "")
                elif btype == "text_end":
                    self.final_text = block.get("content", self.final_text)
                elif btype == "toolcall_end":
                    pass  # tool result arrives via tool_execution_end

    def wait(self, timeout: float) -> bool:
        return self._settled.wait(timeout=timeout)
