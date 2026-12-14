"""ZYRAX Core session over a Pi RPC subprocess.

Each Session owns exactly one ``pi --mode rpc --no-session`` subprocess and its
own RPC communication state. Only one execution may be active per session;
overlapping requests receive an explicit busy response.

The Session is a thin coordinator: it forwards prompts to Pi, collects Pi's
streaming and lifecycle events, and reports them to the caller. Pi owns all
agent reasoning, tool selection/execution, MCP, and model management.
"""

from __future__ import annotations

import json
import threading
import uuid
from typing import Any, Callable, Dict, List, Optional

from zyrax.core.pi_client import PiRpcClient, PiRpcError
from zyrax.utils.logger import get_logger
from zyrax.observability import (
    emit_event_sync,
    EV_SESSION_STARTED,
    EV_SESSION_CLOSED,
    EV_REQUEST_SUBMITTED,
    EV_REQUEST_BUSY,
    EV_EXECUTION_COMPLETED,
    EV_EXECUTION_FAILED,
    EV_EXECUTION_CANCELLED,
)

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
        session_dir: Optional[str] = None,
        persistent_session: bool = False,
    ) -> None:
        self.session_id = session_id
        self.component = component
        self.client = PiRpcClient(
            cli_path=cli_path,
            cwd=cwd,
            provider=provider,
            model=model,
            component=self.component,
            session_id=session_id,
            session_dir=session_dir,
            persistent_session=persistent_session,
        )
        self.state = self.IDLE
        self._state_lock = threading.Lock()
        self._execution_id: Optional[str] = None
        self._request_id: Optional[str] = None
        self._cancel_event_emitted = False
        self._cancel_event_lock = threading.Lock()
        self.logger = get_logger(
            component=self.component,
            session_id=session_id,
        )
        self._collector: Optional["_EventCollector"] = None
        self._request_done = threading.Event()
        self._request_done.set()
        self.approval_mode: str = "ask"
        self._pending_approvals: Dict[str, Dict[str, Any]] = {}
        self._approval_lock = threading.Lock()
        self._process_unsubscribe = self.client.on_event(self._on_client_event)

    _EDIT_ALLOWLIST = frozenset({"read", "write", "edit", "grep", "find", "ls"})

    def is_approval_pending(self, request_id: str) -> bool:
        with self._approval_lock:
            return request_id in self._pending_approvals

    def resolve_approval(self, request_id: str, approved: bool) -> Dict[str, Any]:
        with self._approval_lock:
            pending = self._pending_approvals.pop(request_id, None)
        if pending is None:
            raise KeyError(f"No pending approval request '{request_id}' for session '{self.session_id}'")
        self.client.send_extension_ui_response(request_id, approved)
        return {
            "status": "approved" if approved else "rejected",
            "requestId": request_id,
            "sessionId": self.session_id,
            "toolName": pending.get("toolName"),
        }

    def _on_client_event(self, record: Dict[str, Any]) -> None:
        """Handle Pi process exit and extension_ui_request approval prompts."""
        ev_type = record.get("type")
        if ev_type == "extension_ui_request" and record.get("method") == "confirm":
            req_id = record.get("id")
            if not req_id:
                return
            tool_name = "unknown"
            tool_args: Dict[str, Any] = {}
            try:
                parsed = json.loads(record.get("message") or "{}")
                if isinstance(parsed, dict):
                    tool_name = str(parsed.get("toolName") or tool_name)
                    if isinstance(parsed.get("input"), dict):
                        tool_args = parsed["input"]
            except Exception:
                pass

            if self.approval_mode == "full" or (
                self.approval_mode == "edits" and tool_name in self._EDIT_ALLOWLIST
            ):
                try:
                    self.client.send_extension_ui_response(req_id, True)
                except PiRpcError:
                    pass
                return

            with self._approval_lock:
                self._pending_approvals[req_id] = {
                    "id": req_id,
                    "session_id": self.session_id,
                    "toolName": tool_name,
                    "args": tool_args,
                    "status": "pending",
                }
            return

        if ev_type != "process_exited":
            return
        with self._approval_lock:
            self._pending_approvals.clear()
        with self._state_lock:
            if self.state != self.CLOSED:
                self.state = self.FAILED
        self.logger.error(
            "pi_process_exited",
            data={"event_type": "process_exited", "exit_code": record.get("exit_code")},
        )

    # ---------------------------------------------------------------- lifecycle
    def start(self, timeout: float = 15.0) -> None:
        with self._state_lock:
            if self.state == self.CLOSED:
                raise PiRpcError("session is closed")
            if self.state == self.FAILED:
                raise PiRpcError("session has failed and must be recreated")
        self.client.start(timeout=timeout)
        if not self.client.is_running:
            with self._state_lock:
                self.state = self.FAILED
            raise PiRpcError("Pi subprocess is not running")
        self.logger.info(
            "session_started",
            data={"event_type": "session_started", "provider": self.client.provider, "model": self.client.model},
        )
        emit_event_sync(
            EV_SESSION_STARTED,
            component=self.component,
            session_id=self.session_id,
            message="session started",
            data={"provider": self.client.provider, "model": self.client.model},
        )

    def is_idle(self) -> bool:
        with self._state_lock:
            return self.state == self.IDLE

    def is_executing(self) -> bool:
        with self._state_lock:
            return self.state in (self.EXECUTING, self.SETTLING)

    def get_messages(self, timeout: float = 15.0) -> Dict[str, Any]:
        return self.client.get_messages(timeout=timeout)

    def close(self, timeout: float = 10.0) -> None:
        with self._state_lock:
            if self.state == self.CLOSED:
                return
            self.state = self.CLOSED
        self.client.stop(timeout=timeout)
        self.logger.info("session_closed", data={"event_type": "session_closed"})
        emit_event_sync(
            EV_SESSION_CLOSED,
            component=self.component,
            session_id=self.session_id,
            message="session closed",
        )


    # ------------------------------------------------------------ request flow
    def submit_request(
        self,
        message: str,
        input_channel: str = "text",
        timeout: float = 120.0,
        streaming_behavior: Optional[str] = None,
        on_text_delta: Optional[Callable[[str], None]] = None,
        images: Optional[List[Dict[str, Any]]] = None,
    ) -> RequestResult:
        """Submit a prompt and wait for the execution to settle."""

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
                emit_event_sync(
                    EV_REQUEST_BUSY,
                    component=self.component,
                    session_id=self.session_id,
                    request_id=request_id,
                    execution_id=execution_id,
                    message="request rejected: session busy",
                    data={"input_channel": input_channel, "state": self.state},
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
            self._request_done.clear()
            self._execution_id = execution_id
            self._request_id = request_id
            self._cancel_event_emitted = False

            # One collector owns the complete execution lifecycle.
            collector = _EventCollector(on_delta=on_text_delta)
            self._collector = collector
            unsubscribe = self.client.on_event(collector.on_event)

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
        emit_event_sync(
            EV_REQUEST_SUBMITTED,
            component=self.component,
            session_id=self.session_id,
            request_id=request_id,
            execution_id=execution_id,
            message="request submitted",
            data={"input_channel": input_channel, "prompt_length": len(message)},
        )

        try:
            response = self.client.prompt(
                message,
                images=images,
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
                emit_event_sync(
                    EV_EXECUTION_FAILED,
                    component=self.component,
                    session_id=self.session_id,
                    request_id=request_id,
                    execution_id=execution_id,
                    message="prompt rejected",
                    data={"error": result["error"]},
                )
                return result

            if result["disposition"] == "handled":
                result["status"] = "completed"
                emit_event_sync(
                    EV_EXECUTION_COMPLETED,
                    component=self.component,
                    session_id=self.session_id,
                    request_id=request_id,
                    execution_id=execution_id,
                    message="execution completed (disposition handled)",
                )
                return result

            settled = collector.wait(timeout=timeout)
            collected = collector.snapshot()

            result["events"] = collected["events"]
            result["final_text"] = collected["final_text"]

            if not settled:
                result["status"] = "error"
                result["error"] = "execution settlement timed out"

            elif collected["aborted"]:
                result["status"] = "cancelled"
                result["error"] = "execution aborted"

            elif collected["error"]:
                result["status"] = "error"
                result["error"] = collected["error"]

            elif not result["final_text"].strip():
                result["status"] = "error"
                result["error"] = "Pi execution settled without an assistant text response"

            else:
                result["status"] = "completed"

            self.logger.info(
                "execution_finished",
                data={
                    "event_type": "execution_finished",
                    "request_id": request_id,
                    "execution_id": execution_id,
                    "status": result["status"],
                    "output_length": len(result["final_text"]),
                },
            )
            if result["status"] == "completed":
                emit_event_sync(
                    EV_EXECUTION_COMPLETED,
                    component=self.component,
                    session_id=self.session_id,
                    request_id=request_id,
                    execution_id=execution_id,
                    message="execution completed",
                    data={"output_length": len(result["final_text"])},
                )
            elif result["status"] == "cancelled":
                with self._cancel_event_lock:
                    if not self._cancel_event_emitted:
                        self._cancel_event_emitted = True
                        should_emit = True
                    else:
                        should_emit = False
                if should_emit:
                    emit_event_sync(
                        EV_EXECUTION_CANCELLED,
                        component=self.component,
                        session_id=self.session_id,
                        request_id=request_id,
                        execution_id=execution_id,
                        message="execution cancelled",
                        data={"error": result.get("error"), "status": result["status"]},
                    )
            else:
                emit_event_sync(
                    EV_EXECUTION_FAILED,
                    component=self.component,
                    session_id=self.session_id,
                    request_id=request_id,
                    execution_id=execution_id,
                    message="execution failed",
                    data={"error": result.get("error"), "status": result["status"]},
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

        except Exception as exc:
            result["error"] = f"unexpected error: {exc!r}"
            self.logger.exception(
                "request_unexpected_error",
                data={"event_type": "unexpected_error"},
            )

        finally:
            unsubscribe()

            with self._state_lock:
                if self._collector is collector:
                    self._collector = None

                if self.state not in (self.CLOSED, self.FAILED, self.SETTLING):
                    self.state = self.IDLE if self.client.is_running else self.FAILED
                self._execution_id = None
                self._request_id = None
                self._request_done.set()

        return result


    def abort_request(self, timeout: float = 30.0) -> Dict[str, Any]:
        """Abort the active execution and verify Pi's settlement event."""

        with self._state_lock:
            if self.state not in (self.EXECUTING, self.SETTLING):
                return {
                    "session_id": self.session_id,
                    "status": "not_executing",
                }

            if self.state == self.SETTLING:
                return {
                    "session_id": self.session_id,
                    "status": "busy",
                    "error": "cancellation is already in progress",
                }

            self.state = self.SETTLING
            execution_id = self._execution_id
            request_id = self._request_id
            collector = self._collector

        if collector is None:
            with self._state_lock:
                if self.state != self.CLOSED:
                    self.state = self.FAILED
            return {
                "session_id": self.session_id,
                "request_id": request_id,
                "execution_id": execution_id,
                "status": "error",
                "error": "active execution has no event collector",
            }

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
            abort_success = bool(response.get("success"))

            # Wait on the SAME collector used by submit_request().
            settled = collector.wait(timeout=timeout)
            collected = collector.snapshot()

            aborted = collected["aborted"]

            # A settled event alone may describe ordinary completion racing
            # with the abort request. Require Pi's explicit aborted marker too.
            confirmed = abort_success and settled and aborted

            # A cancelled turn can leave its unfinished task in Pi's conversation
            # history. Once cancellation is confirmed and the agent is settled,
            # start a fresh Pi conversation in the same subprocess before allowing
            # the ZYRAX session to accept another request.
            reset_success = False
            reset_error = None
            if confirmed:
                try:
                    reset_response = self.client.new_session(timeout=min(timeout, 15.0))
                    reset_success = bool(reset_response.get("success"))
                    if not reset_success:
                        reset_error = reset_response.get("error", "Pi new_session was rejected")
                except PiRpcError as exc:
                    reset_error = str(exc)

                if not reset_success:
                    with self._state_lock:
                        if self.state != self.CLOSED:
                            self.state = self.FAILED
                elif not self._request_done.wait(timeout=min(timeout, 10.0)):
                    reset_success = False
                    reset_error = "cancelled request did not finish cleanup after Pi reset"
                    with self._state_lock:
                        if self.state != self.CLOSED:
                            self.state = self.FAILED
                else:
                    with self._state_lock:
                        if self.state == self.SETTLING:
                            self.state = self.IDLE if self.client.is_running else self.FAILED
            else:
                # Without explicit abort confirmation, do not reuse a session
                # whose agent execution state is uncertain.
                with self._state_lock:
                    if self.state != self.CLOSED:
                        self.state = self.FAILED

            self.logger.info(
                "cancellation_completed" if confirmed else "cancellation_unconfirmed",
                data={
                    "event_type": (
                        "cancellation_completed"
                        if confirmed
                        else "cancellation_unconfirmed"
                    ),
                    "request_id": request_id,
                    "execution_id": execution_id,
                    "abort_success": abort_success,
                    "settled": settled,
                    "aborted": aborted,
                    "conversation_reset": reset_success,
                    "reset_error": reset_error,
                },
            )
            if confirmed:
                with self._cancel_event_lock:
                    if not self._cancel_event_emitted:
                        self._cancel_event_emitted = True
                        should_emit = True
                    else:
                        should_emit = False
                if should_emit:
                    emit_event_sync(
                        EV_EXECUTION_CANCELLED,
                        component=self.component,
                        session_id=self.session_id,
                        request_id=request_id,
                        execution_id=execution_id,
                        message="execution cancelled",
                        data={
                            "abort_success": abort_success,
                            "settled": settled,
                            "aborted": aborted,
                            "conversation_reset": reset_success,
                        },
                    )

            return {
                "session_id": self.session_id,
                "request_id": request_id,
                "execution_id": execution_id,
                "status": "cancelled" if confirmed else "error",
                "abort_success": abort_success,
                "aborted": aborted,
                "settled": settled,
                "conversation_reset": reset_success,
                "reset_error": reset_error,
                "error": None if confirmed else "Pi cancellation was not confirmed",
            }

        except PiRpcError as exc:
            with self._state_lock:
                if self.state != self.CLOSED:
                    self.state = self.FAILED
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

    def __init__(self, on_delta: Optional[Callable[[str], None]] = None) -> None:
        self.events: List[Dict[str, Any]] = []
        self.final_text = ""
        self._text_blocks: Dict[int, str] = {}
        self.aborted = False
        self.error: Optional[str] = None
        self._settled = threading.Event()
        self._lock = threading.Lock()
        self._on_delta = on_delta

    def on_event(self, record: Dict[str, Any]) -> None:
        rtype = record.get("type")
        with self._lock:
            self.events.append(record)
            if rtype == "agent_settled":
                self.aborted = bool(record.get("aborted", False))
                self._settled.set()
            elif rtype == "message_update":
                self._accumulate_delta(record.get("assistantMessageEvent") or {})
            elif rtype == "message_end":
                # Final message is a fallback/authoritative source if deltas
                # were not emitted or the stream used a different event shape.
                message = record.get("message") or {}
                if message.get("role") == "assistant":
                    text = self._extract_message_text(message)
                    if text:
                        self.final_text = text
            elif rtype == "extension_error":
                self.error = record.get("error")

    @staticmethod
    def _extract_message_text(message: Dict[str, Any]) -> str:
        parts = message.get("content") or []
        if isinstance(parts, str):
            return parts
        extracted: List[str] = []
        for part in parts:
            if isinstance(part, str):
                extracted.append(part)
            elif isinstance(part, dict) and part.get("type") in ("text", "text_end"):
                value = part.get("text", part.get("content", ""))
                if isinstance(value, str):
                    extracted.append(value)
        return "".join(extracted)

    def _accumulate_delta(self, event: Dict[str, Any]) -> None:
        etype = event.get("type")
        if etype in ("text_delta", "text_end"):
            index = event.get("contentIndex", 0)
            if not isinstance(index, int):
                index = 0
            if etype == "text_delta":
                delta = event.get("delta", "")
                if isinstance(delta, str):
                    self._text_blocks[index] = self._text_blocks.get(index, "") + delta
                    if self._on_delta:
                        # Callback runs on Pi's reader thread; keep it non-blocking.
                        try:
                            self._on_delta(delta)
                        except Exception:
                            pass
            else:
                # text_end carries the complete block, so replace its deltas.
                content = event.get("content")
                if isinstance(content, str):
                    self._text_blocks[index] = content
            self.final_text = "".join(self._text_blocks[i] for i in sorted(self._text_blocks))
        elif etype == "error":
            error = event.get("error") or {}
            self.error = error.get("reason") or str(error)

    def wait(self, timeout: float) -> bool:
        return self._settled.wait(timeout=timeout)


    def snapshot(self) -> Dict[str, Any]:
        """Return a consistent snapshot of collected execution events."""
        with self._lock:
            return {
                "events": list(self.events),
                "final_text": self.final_text,
                "aborted": self.aborted,
                "error": self.error,
            }
