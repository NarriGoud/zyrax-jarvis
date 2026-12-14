"""Pi Coding Agent RPC subprocess client.

Spawns ``pi --mode rpc --no-session`` as a child process and drives it over
strict JSONL stdin/stdout. Stdout and stderr are captured independently on
dedicated reader threads so the execution pipeline never blocks on pipe I/O.

Command/response correlation is by request id. Session events (streaming,
lifecycle, tool execution) are delivered to registered callbacks.

Pi owns all agent reasoning, tool selection/execution, MCP, and model
management. This client is a thin protocol conduit only.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import uuid
from concurrent.futures import Future
from typing import Any, Callable, Dict, List, Optional

from zyrax.utils.logger import get_logger
from zyrax.observability import (
    emit_event_sync,
    EV_PI_PROCESS_STARTED,
    EV_PI_PROCESS_STOPPED,
    EV_PI_PROCESS_EXITED,
    EV_PI_STDERR,
    EV_PI_MALFORMED_JSONL,
    CATEGORY_PI,
)

# One LF-terminated JSON object per record. Split only on LF; strip an
# optional preceding CR to accept CRLF. Never use readline (it splits on
# U+2028/U+2029 which are valid inside JSON strings).
_LF = b"\n"
_CR = b"\r"


class PiRpcError(RuntimeError):
    """Raised for Pi RPC protocol or process failures."""


class PiRpcClient:
    """Client for a single ``pi --mode rpc --no-session`` subprocess."""

    def __init__(
        self,
        cli_path: str,
        cwd: str,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        component: str = "zyrax.core.pi_client",
        session_id: Optional[str] = None,
        session_dir: Optional[str] = None,
        persistent_session: bool = False,
    ) -> None:
        self.cli_path = cli_path
        self.cwd = cwd
        self.provider = provider
        self.model = model
        self.session_id = session_id or str(uuid.uuid4())
        self.session_dir = session_dir
        self.persistent_session = persistent_session
        self.component = component
        self.logger = get_logger(
            component=self.component,
            session_id=self.session_id,
        )
        self.process: Optional[subprocess.Popen] = None
        self._stdin_lock = threading.Lock()
        self._pending: Dict[str, Future] = {}
        self._pending_lock = threading.Lock()
        self._event_callbacks: List[Callable[[Dict[str, Any]], None]] = []
        self._reader_thread: Optional[threading.Thread] = None
        self._stderr_thread: Optional[threading.Thread] = None
        self._stdout_buffer = bytearray()
        self._stderr_tail: List[str] = []
        self._stderr_lock = threading.Lock()
        self._stderr_tail_limit = 80
        self._stderr_event_limit = 100
        self._stderr_event_count = 0
        self._closed = False
        self._exit_code: Optional[int] = None
        self._exit_error: Optional[str] = None

    # ------------------------------------------------------------------ start
    def start(self, timeout: float = 15.0) -> None:
        """Start Pi and verify readiness with a real RPC get_state handshake."""
        if self.process is not None:
            if self.is_running:
                return
            raise PiRpcError(
                "PiRpcClient cannot restart an exited or closed subprocess; create a new client"
            )
        if self._closed:
            raise PiRpcError("PiRpcClient is closed; create a new client")

        if self.persistent_session:
            args = [
                "node", self.cli_path, "--mode", "rpc", "--session-id", self.session_id,
            ]
            if self.session_dir:
                os.makedirs(self.session_dir, exist_ok=True)
                args.extend(["--session-dir", self.session_dir])
        else:
            args = [
                "node", self.cli_path, "--mode", "rpc", "--no-session",
            ]
        if self.provider:
            args.extend(["--provider", self.provider])
        if self.model:
            args.extend(["--model", self.model])

        try:
            self.process = subprocess.Popen(
                args,
                cwd=self.cwd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
        except FileNotFoundError as exc:
            raise PiRpcError(f"Pi executable or Node runtime not found: {exc}") from exc
        except OSError as exc:  # pragma: no cover - platform dependent
            raise PiRpcError(f"failed to start Pi subprocess: {exc}") from exc

        self._reader_thread = threading.Thread(
            target=self._read_stdout,
            name=f"pi-stdout-{self.session_id[:8]}",
            daemon=True,
        )
        self._stderr_thread = threading.Thread(
            target=self._read_stderr,
            name=f"pi-stderr-{self.session_id[:8]}",
            daemon=True,
        )
        self._reader_thread.start()
        self._stderr_thread.start()

        # A live reader thread is not proof that Pi's RPC server is ready.
        # get_state is the protocol-level readiness handshake.
        try:
            response = self.get_state(timeout=timeout)
            if not response.get("success"):
                raise PiRpcError(
                    f"Pi RPC readiness handshake rejected: {response.get('error', response)}"
                )
        except Exception as exc:
            diagnostics = self._diagnostic_suffix()
            self.stop(timeout=2.0)
            if isinstance(exc, PiRpcError):
                raise PiRpcError(f"Pi RPC startup handshake failed: {exc}{diagnostics}") from exc
            raise PiRpcError(f"Pi RPC startup handshake failed: {exc!r}{diagnostics}") from exc

        proc = self.process
        self.logger.info(
            "pi_rpc_started",
            data={
                "event_type": "process_started",
                "provider": self.provider,
                "model": self.model,
                "pid": proc.pid if proc else None,
                "readiness": "get_state",
            },
        )
        emit_event_sync(
            EV_PI_PROCESS_STARTED,
            component=self.component,
            session_id=self.session_id,
            message="Pi RPC process started",
            data={"provider": self.provider, "model": self.model, "pid": proc.pid if proc else None},
        )

    def _diagnostic_suffix(self) -> str:
        with self._stderr_lock:
            lines = list(self._stderr_tail)
        if not lines:
            return ""
        return "\nPi stderr (last lines):\n" + "\n".join(lines[-20:])

    # ------------------------------------------------------------------ stop
    def stop(self, timeout: float = 10.0) -> None:
        """Close stdin, wait for Pi, and terminate it if graceful exit stalls."""
        if self._closed:
            return
        self._closed = True
        proc = self.process
        if proc is not None and proc.stdin is not None:
            try:
                proc.stdin.close()
            except (OSError, ValueError):
                pass

        if proc is not None:
            try:
                self._exit_code = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    proc.terminate()
                except OSError:
                    pass
                try:
                    self._exit_code = proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    try:
                        self._exit_code = proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        self._exit_code = proc.poll()

        # Let reader threads drain EOF and preserve final stderr diagnostics.
        current = threading.current_thread()
        for thread in (self._reader_thread, self._stderr_thread):
            if thread is not None and thread is not current:
                thread.join(timeout=1.0)

        self._reject_pending(PiRpcError("PiRpcClient stopped"))
        self.logger.info(
            "pi_rpc_stopped",
            data={"event_type": "process_stopped", "exit_code": self._exit_code},
        )
        emit_event_sync(
            EV_PI_PROCESS_STOPPED,
            component=self.component,
            session_id=self.session_id,
            message="Pi RPC process stopped",
            data={"exit_code": self._exit_code},
        )

    # ---------------------------------------------------------------- events
    def on_event(self, callback: Callable[[Dict[str, Any]], None]):
        """Register an event callback. Returns an unsubscribe callable."""
        self._event_callbacks.append(callback)

        def unsubscribe() -> None:
            try:
                self._event_callbacks.remove(callback)
            except ValueError:
                pass

        return unsubscribe

    def _dispatch(self, record: Dict[str, Any]) -> None:
        for cb in list(self._event_callbacks):
            try:
                cb(record)
            except Exception:  # pragma: no cover - callback must not kill client
                self.logger.exception("event_callback_failed", data={"event_type": "callback_error"})

    # ---------------------------------------------------------------- commands
    def _next_id(self) -> str:
        return f"zyrax-{uuid.uuid4().hex[:12]}"

    def send_command(
        self, command_type: str, payload: Optional[Dict[str, Any]] = None, timeout: float = 30.0
    ) -> Dict[str, Any]:
        """Send one RPC command and wait for its matching response."""
        if not self.is_running:
            raise PiRpcError("PiRpcClient is not running")
        req_id = self._next_id()
        command: Dict[str, Any] = {"type": command_type, "id": req_id}
        if payload:
            command.update(payload)
        future: Future = Future()
        with self._pending_lock:
            self._pending[req_id] = future
        self._write(command)
        try:
            return future.result(timeout=timeout)
        except Exception:
            with self._pending_lock:
                self._pending.pop(req_id, None)
            raise

    def _write(self, command: Dict[str, Any]) -> None:
        line = (json.dumps(command, ensure_ascii=False) + "\n").encode("utf-8")
        with self._stdin_lock:
            proc = self.process
            if proc is None or proc.stdin is None:
                raise PiRpcError("Pi subprocess stdin is not available")
            try:
                proc.stdin.write(line)
                proc.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise PiRpcError(f"failed to write to Pi stdin: {exc}") from exc

    def _reject_pending(self, error: Exception) -> None:
        with self._pending_lock:
            pending = list(self._pending.items())
            self._pending.clear()
        for req_id, future in pending:
            if not future.done():
                future.set_exception(error)

    # ---------------------------------------------------------------- readers
    def _read_stdout(self) -> None:
        proc = self.process
        if proc is None or proc.stdout is None:
            return
        try:
            # Read until EOF even during stop(); the process owns pipe closure.
            while True:
                chunk = proc.stdout.read(65536)
                if not chunk:
                    break
                self._stdout_buffer.extend(chunk)
                while _LF in self._stdout_buffer:
                    line, self._stdout_buffer = self._stdout_buffer.split(_LF, 1)
                    if line.endswith(_CR):
                        line = line[:-1]
                    if line.strip():
                        self._handle_line(line)
            if self._stdout_buffer.strip():
                # A final unterminated JSONL record is still worth processing.
                self._handle_line(bytes(self._stdout_buffer))
                self._stdout_buffer.clear()
        except (OSError, ValueError) as exc:
            self._exit_error = f"stdout read failed: {exc!r}"
            self.logger.error(
                "pi_stdout_read_failed",
                data={"event_type": "stdout_read_failed", "error": self._exit_error},
            )
        finally:
            # EOF means the RPC channel is gone. Confirm/reap the process before
            # publishing a process-exit event; poll() alone can return None here.
            if not self._closed:
                try:
                    self._exit_code = proc.wait(timeout=2.0)
                except subprocess.TimeoutExpired:
                    self.logger.error(
                        "pi_stdout_closed_process_alive",
                        data={"event_type": "stdout_closed_process_alive", "pid": proc.pid},
                    )
                    try:
                        proc.terminate()
                        self._exit_code = proc.wait(timeout=3.0)
                    except (OSError, subprocess.TimeoutExpired):
                        try:
                            proc.kill()
                            self._exit_code = proc.wait(timeout=3.0)
                        except (OSError, subprocess.TimeoutExpired):
                            self._exit_code = proc.poll()
                except OSError as exc:
                    self._exit_error = f"process wait failed: {exc!r}"
                    self._exit_code = proc.poll()

                if self._stderr_thread is not None and self._stderr_thread is not threading.current_thread():
                    self._stderr_thread.join(timeout=1.0)
                self._reject_pending(
                    PiRpcError(
                        f"Pi RPC stdout closed (exit_code={self._exit_code})"
                        f"{self._diagnostic_suffix()}"
                    )
                )
                self._dispatch(
                    {
                        "type": "process_exited",
                        "exit_code": self._exit_code,
                        "exit_error": self._exit_error,
                    }
                )
                emit_event_sync(
                    EV_PI_PROCESS_EXITED,
                    component=self.component,
                    session_id=self.session_id,
                    message="Pi RPC process exited",
                    data={"exit_code": self._exit_code, "exit_error": self._exit_error},
                )

    def _read_stderr(self) -> None:
        proc = self.process
        if proc is None or proc.stderr is None:
            return
        pending = ""
        try:
            while True:
                chunk = proc.stderr.read(65536)
                if not chunk:
                    break
                pending += chunk.decode("utf-8", errors="replace")
                lines = pending.splitlines(keepends=True)
                pending = ""
                for index, line in enumerate(lines):
                    if line.endswith(("\n", "\r")):
                        clean = line.rstrip("\r\n")
                    else:
                        pending = line
                        if index != len(lines) - 1:
                            clean = line
                        else:
                            continue
                    if clean.strip():
                        with self._stderr_lock:
                            self._stderr_tail.append(clean)
                            del self._stderr_tail[:-self._stderr_tail_limit]
                        self.logger.warning(
                            "pi_stderr",
                            data={"event_type": "stderr", "text": clean},
                        )
                        if self._stderr_event_count < self._stderr_event_limit:
                            self._stderr_event_count += 1
                            emit_event_sync(
                                EV_PI_STDERR,
                                component=self.component,
                                session_id=self.session_id,
                                message="Pi stderr",
                                data={"text": clean},
                            )
            if pending.strip():
                with self._stderr_lock:
                    self._stderr_tail.append(pending)
                    del self._stderr_tail[:-self._stderr_tail_limit]
                self.logger.warning(
                    "pi_stderr",
                    data={"event_type": "stderr", "text": pending},
                )
                if self._stderr_event_count < self._stderr_event_limit:
                    self._stderr_event_count += 1
                    emit_event_sync(
                        EV_PI_STDERR,
                        component=self.component,
                        session_id=self.session_id,
                        message="Pi stderr",
                        data={"text": pending},
                    )
        except (OSError, ValueError) as exc:
            self.logger.warning(
                "pi_stderr_read_failed",
                data={"event_type": "stderr_read_failed", "error": repr(exc)},
            )

    def _handle_line(self, line: bytes) -> None:
        try:
            record = json.loads(line.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            self.logger.warning(
                "pi_malformed_jsonl",
                data={"event_type": "malformed_jsonl", "error": str(exc)},
            )
            emit_event_sync(
                EV_PI_MALFORMED_JSONL,
                component=self.component,
                session_id=self.session_id,
                message="malformed JSONL from Pi",
                data={"error": str(exc)},
            )
            return
        if not isinstance(record, dict):
            return
        req_id = record.get("id")
        if record.get("type") == "response" and req_id:
            with self._pending_lock:
                future = self._pending.pop(req_id, None)
            if future is not None and not future.done():
                future.set_result(record)
            return
        # Session event: no command correlation.
        self._dispatch(record)

    # ---------------------------------------------------------------- API
    def get_state(self, timeout: float = 15.0) -> Dict[str, Any]:
        return self.send_command("get_state", timeout=timeout)

    def prompt(
        self,
        message: str,
        streaming_behavior: Optional[str] = None,
        images: Optional[List[Dict[str, Any]]] = None,
        timeout: float = 30.0,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {"message": message}
        if streaming_behavior:
            payload["streamingBehavior"] = streaming_behavior
        if images:
            payload["images"] = images
        return self.send_command("prompt", payload, timeout=timeout)

    def abort(self, timeout: float = 30.0) -> Dict[str, Any]:
        return self.send_command("abort", timeout=timeout)

    def set_model(self, provider: str, model_id: str, timeout: float = 15.0) -> Dict[str, Any]:
        return self.send_command(
            "set_model", {"provider": provider, "modelId": model_id}, timeout=timeout
        )

    def set_thinking_level(self, level: str, timeout: float = 15.0) -> Dict[str, Any]:
        return self.send_command(
            "set_thinking_level", {"level": level}, timeout=timeout
        )

    def send_extension_ui_response(self, request_id: str, confirmed: bool) -> None:
        """Send an extension_ui_response back to Pi's stdin without waiting for a command ack."""
        if self.process is None or self.process.stdin is None or not self.is_running:
            raise PiRpcError("Pi subprocess is not running")
        payload = {
            "type": "extension_ui_response",
            "id": request_id,
            "confirmed": bool(confirmed),
        }
        line = (json.dumps(payload, separators=(",", ":")) + "\n").encode("utf-8")
        with self._stdin_lock:
            self.process.stdin.write(line)
            self.process.stdin.flush()

    def new_session(self, timeout: float = 15.0) -> Dict[str, Any]:
        return self.send_command("new_session", timeout=timeout)

    def get_available_models(self, timeout: float = 15.0) -> Dict[str, Any]:
        return self.send_command("get_available_models", timeout=timeout)

    def get_messages(self, timeout: float = 15.0) -> Dict[str, Any]:
        return self.send_command("get_messages", timeout=timeout)

    @property
    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None and not self._closed

