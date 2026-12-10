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
import queue
import subprocess
import sys
import threading
import uuid
from concurrent.futures import Future
from typing import Any, Callable, Dict, List, Optional

from zyrax.utils.logger import get_logger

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
    ) -> None:
        self.cli_path = cli_path
        self.cwd = cwd
        self.provider = provider
        self.model = model
        self.session_id = session_id or str(uuid.uuid4())
        self.logger = get_logger(
            component=component,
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
        self._started = threading.Event()
        self._closed = False
        self._exit_code: Optional[int] = None
        self._exit_error: Optional[str] = None

    # ------------------------------------------------------------------ start
    def start(self, timeout: float = 15.0) -> None:
        """Start the Pi subprocess and reader threads."""
        if self.process is not None:
            if self.is_running:
                return
            raise PiRpcError("PiRpcClient cannot restart an exited or closed subprocess; create a new client")
        if self._closed:
            raise PiRpcError("PiRpcClient is closed; create a new client")
        args = [
            "node",
            self.cli_path,
            "--mode",
            "rpc",
            "--no-session",
            "--approve",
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
            )
        except FileNotFoundError as exc:
            raise PiRpcError(f"node executable not found: {exc}") from exc
        except OSError as exc:  # pragma: no cover - platform dependent
            raise PiRpcError(f"failed to start Pi subprocess: {exc}") from exc

        assert self.process.stdin is not None
        assert self.process.stdout is not None
        assert self.process.stderr is not None

        self._reader_thread = threading.Thread(
            target=self._read_stdout, name=f"pi-readout-{self.session_id[:8]}", daemon=True
        )
        self._stderr_thread = threading.Thread(
            target=self._read_stderr, name=f"pi-err-{self.session_id[:8]}", daemon=True
        )
        self._reader_thread.start()
        self._stderr_thread.start()

        # Give Pi a moment to initialize; detect immediate exit.
        if not self._started.wait(timeout):
            code = self.process.poll()
            if code is None:
                self.stop()
                raise PiRpcError("Pi subprocess did not become ready in time")
            self._exit_code = code
            self.stop()
            raise PiRpcError(f"Pi subprocess exited during startup (code={code})")

        self.logger.info(
            "pi_rpc_started",
            data={
                "event_type": "process_started",
                "provider": self.provider,
                "model": self.model,
                "pid": self.process.pid,
            },
        )

    # ------------------------------------------------------------------ stop
    def stop(self, timeout: float = 10.0) -> None:
        """Orderly shutdown: close stdin, wait for exit, then kill if needed."""
        if self._closed:
            return
        self._closed = True
        proc = self.process
        if proc is not None and proc.stdin is not None:
            try:
                proc.stdin.close()
            except OSError:
                pass
        if proc is not None:
            try:
                proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    proc.terminate()
                except OSError:
                    pass
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    try:
                        proc.kill()
                    except OSError:
                        pass
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        pass
        self._reject_pending(PiRpcError("PiRpcClient stopped"))
        self.logger.info(
            "pi_rpc_stopped",
            data={"event_type": "process_stopped", "exit_code": self._exit_code},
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
        if self._closed or self.process is None:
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
            self._started.set()
            while not self._closed:
                chunk = proc.stdout.read1(65536)
                if not chunk:
                    break
                self._stdout_buffer.extend(chunk)
                while _LF in self._stdout_buffer:
                    line, self._stdout_buffer = self._stdout_buffer.split(_LF, 1)
                    if line.endswith(_CR):
                        line = line[:-1]
                    if not line.strip():
                        continue
                    self._handle_line(line)
        except (OSError, ValueError) as exc:
            self._exit_error = f"stdout read failed: {exc!r}"
        finally:
            # Process terminated: reject pending and dispatch exit event.
            try:
                self._exit_code = proc.poll()
            except Exception:
                self._exit_code = -1
            self._reject_pending(PiRpcError(f"Pi subprocess stdout closed (exit_code={self._exit_code})"))
            self._dispatch({"type": "process_exited", "exit_code": self._exit_code})

    def _read_stderr(self) -> None:
        proc = self.process
        if proc is None or proc.stderr is None:
            return
        try:
            while not self._closed:
                chunk = proc.stderr.read1(65536)
                if not chunk:
                    break
                text = chunk.decode("utf-8", errors="replace")
                for line in text.splitlines():
                    if line.strip():
                        self.logger.warning(
                            "pi_stderr",
                            data={"event_type": "stderr", "text": line},
                        )
        except (OSError, ValueError):
            pass

    def _handle_line(self, line: bytes) -> None:
        try:
            record = json.loads(line.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            self.logger.warning(
                "pi_malformed_jsonl",
                data={"event_type": "malformed_jsonl", "error": str(exc)},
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

    def new_session(self, timeout: float = 15.0) -> Dict[str, Any]:
        return self.send_command("new_session", timeout=timeout)

    def get_available_models(self, timeout: float = 15.0) -> Dict[str, Any]:
        return self.send_command("get_available_models", timeout=timeout)

    @property
    def is_running(self) -> bool:
        return self.process is not None and self.process.poll() is None and not self._closed
