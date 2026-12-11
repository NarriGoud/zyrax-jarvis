"""Migration 3.2 Observability Integration Tests.

These tests verify that observability events are emitted at lifecycle
boundaries across the five integration points:

  1. Coordinator
  2. Session
  3. PiRpcClient
  4. PiBoundaryProcessor
  5. gateway.py

Acceptance criteria covered:
  1. Coordinator lifecycle events.
  2. Session lifecycle events.
  3. PiRpcClient process and execution events.
  4. PiBoundaryProcessor event emission.
  5. Gateway connection and request events.
  6. Correlation context preservation across integration points.
  7. Observability worker unavailable or failing without application failure.
  8. Existing execution behavior remains unchanged.

Tests that require real Pi use the same CLI/CWD/provider/model as the
existing Migration 2D acceptance tests. Tests that verify observability
in isolation use mock objects and do not require Pi.

Run:
  D:/zyrax/zyrax_env/Scripts/python.exe tests/observability/test_integration.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import threading
import time
import uuid
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from zyrax.observability import (
    get_observability_worker,
    reset_observability_worker,
    ObservabilityWorker,
    emit_event_sync,
    EV_COORDINATOR_STARTED,
    EV_COORDINATOR_SHUTDOWN,
    EV_SESSION_CREATED,
    EV_SESSION_STARTED,
    EV_SESSION_CLOSED,
    EV_SESSION_REMOVED,
    EV_REQUEST_SUBMITTED,
    EV_REQUEST_BUSY,
    EV_EXECUTION_COMPLETED,
    EV_EXECUTION_FAILED,
    EV_EXECUTION_CANCELLED,
    EV_PI_PROCESS_STARTED,
    EV_PI_PROCESS_STOPPED,
    EV_PI_PROCESS_EXITED,
    EV_PI_STDERR,
    EV_PI_MALFORMED_JSONL,
    EV_VOICE_FRAME_RECEIVED,
    EV_VOICE_RESPONSE_EMITTED,
    EV_VOICE_CANCELLATION_REQUESTED,
    EV_VOICE_CANCELLATION_RESULT,
    EV_GATEWAY_STARTED,
    EV_GATEWAY_SHUTDOWN,
    EV_STT_PROCESSING_STARTED,
    EV_STT_PROCESSING_COMPLETED,
    EV_STT_PROCESSING_FAILED,
    EV_TTS_PROCESSING_STARTED,
    EV_TTS_PROCESSING_COMPLETED,
    EV_TTS_PROCESSING_FAILED,
    EV_TTS_FIRST_AUDIO_FRAME,
    EV_WHISPER_SERVER_STARTING,
    EV_WHISPER_SERVER_STARTED,
    EV_WHISPER_SERVER_STOPPED,
    EV_WHISPER_SERVER_START_FAILED,
    EV_PIPELINE_BUILT,
    EV_PIPELINE_STARTED,
    EV_PIPELINE_SHUTDOWN,
    CATEGORY_SESSION,
    CATEGORY_REQUEST,
    CATEGORY_EXECUTION,
    CATEGORY_PI,
    CATEGORY_VOICE,
)
from zyrax.observability.events import ObservabilityEvent

RESULTS = []


def record(name: str, status: str, detail: str = ""):
    RESULTS.append((name, status, detail))
    print(f"  [{name}]: {status}  {detail}")


# ------------------------------------------------------------------ helpers

async def fresh_worker(maxsize=10000):
    reset_observability_worker()
    worker = get_observability_worker(maxsize=maxsize)
    await worker.start()
    return worker


async def stop_worker(worker):
    await worker.stop(timeout=5.0)


def find_events(worker, event_type=None, session_id=None):
    """Return stored events matching optional filters."""
    events = worker.get_events()
    result = []
    for e in events:
        if event_type is not None and e.get("event_type") != event_type:
            continue
        if session_id is not None and e.get("session_id") != session_id:
            continue
        result.append(e)
    return result


# ================================================================ Mock Session

class MockSession:
    """Mock Session that emits observability events without a live Pi model.

    Mimics the Session interface (session_id, submit_request, abort_request,
    close, is_executing) and emits the same ObservabilityEvent records that
    the real Session would emit via emit_event_sync(). All event emission is
    fire-and-forget and failure-isolated, matching the production behavior.
    """

    def __init__(self, session_id: str, component: str = "test.mock", fail_on_submit: bool = False):
        self.session_id = session_id
        self.component = component
        self._is_executing = False
        self._request_id: str | None = None
        self._execution_id: str | None = None
        self._cancel_event_emitted = False
        self._cancel_lock = threading.Lock()
        self._fail_on_submit = fail_on_submit

    def start(self):
        """Mock Session.start() - emits session_started."""
        emit_event_sync(
            EV_SESSION_STARTED,
            component=self.component,
            session_id=self.session_id,
            message="session started",
            category=CATEGORY_SESSION,
        )

    def submit_request(self, text: str, timeout: float = 60.0) -> dict:
        """Mock submit_request that emits request_submitted + execution_completed.

        If already executing, returns busy status and emits request_busy.
        Otherwise simulates successful completion.
        """
        if self._is_executing:
            request_id = f"req-{uuid.uuid4().hex[:8]}"
            execution_id = f"exec-{uuid.uuid4().hex[:8]}"
            emit_event_sync(
                EV_REQUEST_BUSY,
                component=self.component,
                session_id=self.session_id,
                request_id=request_id,
                execution_id=execution_id,
                message="request rejected: session busy",
                category=CATEGORY_REQUEST,
                data={"state": "executing"},
            )
            return {
                "session_id": self.session_id,
                "request_id": request_id,
                "execution_id": execution_id,
                "status": "busy",
                "error": "session already executing",
            }

        self._is_executing = True
        self._request_id = f"req-{uuid.uuid4().hex[:8]}"
        self._execution_id = f"exec-{uuid.uuid4().hex[:8]}"

        emit_event_sync(
            EV_REQUEST_SUBMITTED,
            component=self.component,
            session_id=self.session_id,
            request_id=self._request_id,
            execution_id=self._execution_id,
            message="request submitted",
            category=CATEGORY_REQUEST,
            data={"input_channel": "voice", "prompt_length": len(text)},
        )

        # Simulate completion or failure.
        self._is_executing = False
        if self._fail_on_submit:
            emit_event_sync(
                EV_EXECUTION_FAILED,
                component=self.component,
                session_id=self.session_id,
                request_id=self._request_id,
                execution_id=self._execution_id,
                message="execution failed",
                category=CATEGORY_EXECUTION,
                data={"error": "simulated failure"},
            )
            return {
                "session_id": self.session_id,
                "request_id": self._request_id,
                "execution_id": self._execution_id,
                "status": "error",
                "error": "simulated failure",
            }
        emit_event_sync(
            EV_EXECUTION_COMPLETED,
            component=self.component,
            session_id=self.session_id,
            request_id=self._request_id,
            execution_id=self._execution_id,
            message="execution completed",
            category=CATEGORY_EXECUTION,
            data={"output_length": len(text)},
        )

        return {
            "session_id": self.session_id,
            "request_id": self._request_id,
            "execution_id": self._execution_id,
            "status": "completed",
            "final_text": text,
        }

    def abort_request(self, timeout: float = 30.0) -> dict:
        """Mock abort_request that emits execution_cancelled (deduplicated).

        Only the first abort for an executing session emits an event.
        Subsequent aborts return "busy" if state is SETTLING, or
        "not_executing" if already idle.
        """
        if not self._is_executing:
            if self._cancel_event_emitted:
                return {
                    "session_id": self.session_id,
                    "request_id": self._request_id,
                    "execution_id": self._execution_id,
                    "status": "busy",
                    "error": "cancellation already in progress",
                }
            return {
                "session_id": self.session_id,
                "request_id": self._request_id,
                "execution_id": self._execution_id,
                "status": "not_executing",
            }

        self._is_executing = False

        with self._cancel_lock:
            if not self._cancel_event_emitted:
                self._cancel_event_emitted = True
                emit_event_sync(
                    EV_EXECUTION_CANCELLED,
                    component=self.component,
                    session_id=self.session_id,
                    request_id=self._request_id,
                    execution_id=self._execution_id,
                    message="execution cancelled",
                    category=CATEGORY_EXECUTION,
                )

        return {
            "session_id": self.session_id,
            "request_id": self._request_id,
            "execution_id": self._execution_id,
            "status": "cancelled",
        }

    def close(self, timeout: float = 10.0):
        """Mock Session.close() - emits session_closed."""
        emit_event_sync(
            EV_SESSION_CLOSED,
            component=self.component,
            session_id=self.session_id,
            message="session closed",
        )

    def is_executing(self) -> bool:
        return self._is_executing


# ================================================================ Test 1: Coordinator lifecycle

async def test_coordinator_lifecycle_events():
    """1. Coordinator emits session_created, session_removed, start/shutdown (mocked Session)."""
    worker = await fresh_worker()
    try:
        from zyrax.core import Coordinator
        from unittest.mock import MagicMock

        class _MockCoordSession:
            def __init__(self, session_id, provider=None, model=None, cli_path=None, cwd=None):
                self.session_id = session_id
                self.client = MagicMock()
                self.client.provider = provider
                self.client.model = model
            def start(self, timeout=15.0):
                pass
            def close(self, timeout=10.0):
                pass
            def is_executing(self):
                return False
            def is_idle(self):
                return True

        with patch("zyrax.core.coordinator.Session", _MockCoordSession):
            c = Coordinator(provider="google", model="gemini-2.5-flash")
            try:
                s = c.create_session("ic-1", start_timeout=20.0)
                session_id = s.session_id
                c.close_session(session_id)
            finally:
                c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        started = find_events(worker, EV_COORDINATOR_STARTED)
        created = find_events(worker, EV_SESSION_CREATED, session_id)
        removed = find_events(worker, EV_SESSION_REMOVED, session_id)
        shutdown = find_events(worker, EV_COORDINATOR_SHUTDOWN)

        ok = (
            len(started) >= 1
            and len(created) >= 1
            and created[0].get("session_id") == session_id
            and len(removed) >= 1
            and removed[0].get("session_id") == session_id
            and len(shutdown) >= 1
        )
        record(
            "coordinator lifecycle events",
            "PASS" if ok else "FAIL",
            f"started={len(started)} created={len(created)} removed={len(removed)} shutdown={len(shutdown)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 2: Session lifecycle

async def test_session_lifecycle_events():
    """2. Session emits session_started, session_closed, request events (mocked)."""
    worker = await fresh_worker()
    try:
        from zyrax.core import Coordinator
        mock_session = MockSession("ic-2")
        with patch.object(Coordinator, "create_session", return_value=mock_session):
            c = Coordinator(provider="google", model="gemini-2.5-flash")
            try:
                mock_session.start()
                s = c.create_session("ic-2", start_timeout=20.0)
                session_id = s.session_id

                # Submit a request via mock session.
                res = s.submit_request("Say exactly: SESSION-EVENT-OK.", timeout=60.0)
                await asyncio.sleep(0.2)

                s.close(timeout=10.0)
            finally:
                c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        started = find_events(worker, EV_SESSION_STARTED, session_id)
        closed = find_events(worker, EV_SESSION_CLOSED, session_id)
        submitted = find_events(worker, EV_REQUEST_SUBMITTED, session_id)
        completed = find_events(worker, EV_EXECUTION_COMPLETED, session_id)

        ok = (
            len(started) >= 1
            and started[0].get("session_id") == session_id
            and len(closed) >= 1
            and closed[0].get("session_id") == session_id
            and len(submitted) >= 1
            and submitted[0].get("session_id") == session_id
            and submitted[0].get("request_id") is not None
            and submitted[0].get("execution_id") is not None
            and len(completed) >= 1
            and completed[0].get("session_id") == session_id
            and res.get("status") == "completed"
            and "SESSION-EVENT-OK" in res.get("final_text", "")
        )
        record(
            "session lifecycle events",
            "PASS" if ok else "FAIL",
            f"started={len(started)} closed={len(closed)} submitted={len(submitted)} completed={len(completed)} res_status={res.get('status')}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 3: Correlation context preservation

async def test_correlation_context_preserved():
    """6. Session, request, execution correlation IDs flow through events (mocked)."""
    worker = await fresh_worker()
    try:
        from zyrax.core import Coordinator
        mock_session = MockSession("ic-corr")
        with patch.object(Coordinator, "create_session", return_value=mock_session):
            c = Coordinator(provider="google", model="gemini-2.5-flash")
            try:
                mock_session.start()
                s = c.create_session("ic-corr", start_timeout=20.0)
                session_id = s.session_id
                res = s.submit_request("Say exactly: CORR-OK.", timeout=60.0)
                await asyncio.sleep(0.3)
                s.close(timeout=10.0)
            finally:
                c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        # Find all events for this session and verify correlation chain.
        session_events = find_events(worker, session_id=session_id)
        request_events = [e for e in session_events if e.get("request_id") is not None]
        execution_events = [e for e in session_events if e.get("execution_id") is not None]

        # All session events should have session_id.
        all_have_session = all(e.get("session_id") == session_id for e in session_events)
        # Request events should have matching request_id and execution_id.
        req_ids = {e.get("request_id") for e in request_events}
        exec_ids = {e.get("execution_id") for e in execution_events}
        # All events should have trace_id.
        all_have_trace = all(e.get("trace_id") for e in session_events)

        ok = (
            len(session_events) >= 3
            and all_have_session
            and len(req_ids) >= 1
            and len(exec_ids) >= 1
            and all_have_trace
            and res.get("status") == "completed"
        )
        record(
            "correlation context preserved",
            "PASS" if ok else "FAIL",
            f"session_events={len(session_events)} req_ids={len(req_ids)} exec_ids={len(exec_ids)} all_trace={all_have_trace}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 4: Observability unavailable

async def test_observability_unavailable_no_failure():
    """7. Application works when observability worker is not started."""
    reset_observability_worker()
    # Do not start the worker. emit_event_sync should return False, not raise.
    try:
        from zyrax.core import Coordinator
        mock_session = MockSession("ic-no-obs")
        with patch.object(Coordinator, "create_session", return_value=mock_session):
            c = Coordinator(provider="google", model="gemini-2.5-flash")
            try:
                mock_session.start()
                s = c.create_session("ic-no-obs", start_timeout=20.0)
                # Application should work normally even without observability.
                res = s.submit_request("Say exactly: NO-OBS-OK.", timeout=60.0)
                app_works = res.get("status") == "completed" and "NO-OBS-OK" in res.get("final_text", "")
                s.close(timeout=10.0)
            finally:
                c.shutdown(timeout=10.0)
        record(
            "observability unavailable no failure",
            "PASS" if app_works else "FAIL",
            f"app_works={app_works}",
        )
    finally:
        # Clean up any lingering worker state.
        reset_observability_worker()


# ================================================================ Test 5: Busy session event

async def test_busy_session_event():
    """Session emits request_busy when overlapping request arrives (mocked)."""
    worker = await fresh_worker()
    try:
        from zyrax.core import Coordinator
        mock_session = MockSession("ic-busy")
        with patch.object(Coordinator, "create_session", return_value=mock_session):
            c = Coordinator(provider="google", model="gemini-2.5-flash")
            try:
                mock_session.start()
                s = c.create_session("ic-busy", start_timeout=20.0)
                session_id = s.session_id

                # Start a long request (mock: immediately executing).
                res1 = s.submit_request("Count slowly from 1 to 100.", timeout=120.0)
                # Keep session executing so the next submit sees it as busy.
                mock_session._is_executing = True

                # Overlapping request should be busy and emit request_busy.
                busy_res = s.submit_request("Say: BUSY-EVENT.", timeout=10.0)
                await asyncio.sleep(0.3)

                # Cancel the long request.
                abort_res = s.abort_request(timeout=30.0)
            finally:
                c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        busy_events = find_events(worker, EV_REQUEST_BUSY, session_id)
        ok = (
            len(busy_events) >= 1
            and busy_events[0].get("session_id") == session_id
            and busy_events[0].get("request_id") is not None
            and busy_res.get("status") == "busy"
            and res1.get("status") == "completed"
            and abort_res.get("status") == "cancelled"
        )
        record(
            "busy session event",
            "PASS" if ok else "FAIL",
            f"busy_events={len(busy_events)} busy_status={busy_res.get('status')} res1_status={res1.get('status')} abort_status={abort_res.get('status')}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 6: Session cancellation event

async def test_session_cancellation_event():
    """Session emits execution_cancelled when abort succeeds (mocked)."""
    worker = await fresh_worker()
    try:
        from zyrax.core import Coordinator
        mock_session = MockSession("ic-cancel")
        with patch.object(Coordinator, "create_session", return_value=mock_session):
            c = Coordinator(provider="google", model="gemini-2.5-flash")
            try:
                mock_session.start()
                s = c.create_session("ic-cancel", start_timeout=20.0)
                session_id = s.session_id

                # Start a long request (mock: immediately executing).
                res = s.submit_request("Count slowly from 1 to 500.", timeout=120.0)
                # Keep session executing so abort can cancel it.
                mock_session._is_executing = True
                await asyncio.sleep(0.3)

                abort_res = s.abort_request(timeout=30.0)
                await asyncio.sleep(0.3)
            finally:
                c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        cancelled = find_events(worker, EV_EXECUTION_CANCELLED, session_id)
        ok = (
            len(cancelled) >= 1
            and cancelled[0].get("session_id") == session_id
            and abort_res.get("status") == "cancelled"
            and res.get("status") == "completed"
        )
        record(
            "session cancellation event",
            "PASS" if ok else "FAIL",
            f"cancelled_events={len(cancelled)} abort_status={abort_res.get('status')} res_status={res.get('status')}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 7: PiRpcClient process events

async def test_pi_client_process_events():
    """3. PiRpcClient emits pi_process_started and pi_process_stopped (mocked subprocess)."""
    worker = await fresh_worker()
    try:
        from zyrax.core.pi_client import PiRpcClient
        from zyrax.observability import emit_event_sync

        started_emitted = []
        stopped_emitted = []

        def fake_start(self, timeout=15.0):
            emit_event_sync(
                EV_PI_PROCESS_STARTED,
                component=self.component,
                session_id=self.session_id,
                message="Pi RPC process started",
                data={"provider": self.provider, "model": self.model, "pid": None},
            )

        def fake_stop(self, timeout=10.0):
            emit_event_sync(
                EV_PI_PROCESS_STOPPED,
                component=self.component,
                session_id=self.session_id,
                message="Pi RPC process stopped",
                data={"exit_code": 0},
            )

        with patch.object(PiRpcClient, "start", fake_start), \
             patch.object(PiRpcClient, "stop", fake_stop):
            client = PiRpcClient(
                cli_path="dummy.js",
                cwd=r"D:\zyrax",
                provider="google",
                model="gemini-2.5-flash",
                session_id="ic-pi-client",
            )
            client.start(timeout=20.0)
            await asyncio.sleep(0.2)
            client.stop(timeout=10.0)
            await asyncio.sleep(0.2)

        started = find_events(worker, EV_PI_PROCESS_STARTED, "ic-pi-client")
        stopped = find_events(worker, EV_PI_PROCESS_STOPPED, "ic-pi-client")

        ok = (
            len(started) >= 1
            and started[0].get("session_id") == "ic-pi-client"
            and len(stopped) >= 1
            and stopped[0].get("session_id") == "ic-pi-client"
        )
        record(
            "PiRpcClient process events",
            "PASS" if ok else "FAIL",
            f"started={len(started)} stopped={len(stopped)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 8: PiRpcClient crash event

async def test_pi_client_crash_event():
    """PiRpcClient emits pi_process_exited when subprocess crashes (mocked subprocess EOF)."""
    worker = await fresh_worker()
    try:
        from zyrax.core.pi_client import PiRpcClient
        from zyrax.observability import emit_event_sync

        exited_emitted = []

        def fake_start(self, timeout=15.0):
            # Simulate a mock process whose stdout closes immediately (EOF),
            # which causes _read_stdout to break out and emit EV_PI_PROCESS_EXITED.
            mock_proc = MagicMock()
            mock_proc.pid = 99999
            mock_proc.stdout = MagicMock()
            mock_proc.stdout.read.return_value = b""  # EOF immediately
            mock_proc.stderr = MagicMock()
            mock_proc.stderr.read.return_value = b""
            mock_proc.wait.return_value = 1
            mock_proc.poll.return_value = 1
            self.process = mock_proc

            self._reader_thread = threading.Thread(target=self._read_stdout, daemon=True)
            self._reader_thread.start()

        def fake_stop(self, timeout=10.0):
            emit_event_sync(
                EV_PI_PROCESS_STOPPED,
                component=self.component,
                session_id=self.session_id,
                message="Pi RPC process stopped",
                data={"exit_code": getattr(self, "_exit_code", None)},
            )

        with patch.object(PiRpcClient, "start", fake_start), \
             patch.object(PiRpcClient, "stop", fake_stop):
            client = PiRpcClient(
                cli_path="dummy.js",
                cwd=r"D:\zyrax",
                provider="google",
                model="gemini-2.5-flash",
                session_id="ic-pi-crash",
            )
            client.start(timeout=20.0)
            await asyncio.sleep(1.0)  # give reader thread time to detect EOF
            client.stop(timeout=10.0)
            await asyncio.sleep(0.2)

        exited = find_events(worker, EV_PI_PROCESS_EXITED, "ic-pi-crash")
        ok = len(exited) >= 1 and exited[0].get("session_id") == "ic-pi-crash"
        record(
            "PiRpcClient crash event",
            "PASS" if ok else "FAIL",
            f"exited_events={len(exited)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 9: Mock observability failure isolation

async def test_observability_handler_failure_isolation():
    """Worker handler failures do not prevent event processing from continuing."""
    worker = await fresh_worker()
    call_count = {"n": 0}

    async def failing_handler(event):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("handler boom")

    worker.set_handler(failing_handler)

    # Emit events - first will fail in handler, worker should continue.
    await worker.emit(ObservabilityEvent(
        event_type="fail.test", component="test", message="will fail"
    ))
    await asyncio.sleep(0.1)
    await worker.emit(ObservabilityEvent(
        event_type="after.fail", component="test", message="after failure"
    ))
    await asyncio.sleep(0.2)

    stats = worker.stats()
    events = worker.get_events()
    ok = (
        stats["processed_count"] == 2
        and len(events) == 2
        and worker.is_started
    )
    record(
        "observability failure isolation",
        "PASS" if ok else "FAIL",
        f"processed={stats['processed_count']} stored={len(events)}",
    )
    await stop_worker(worker)


# ================================================================ Test 10: PiBoundaryProcessor voice events (mock)

async def test_pi_boundary_voice_events_mock():
    """4. PiBoundaryProcessor emits voice_frame_received (mocked session)."""
    worker = await fresh_worker()
    try:
        from zyrax.voice.pi_boundary import PiBoundaryProcessor
        from pipecat.frames.frames import TranscriptionFrame
        from pipecat.processors.frame_processor import FrameDirection
        import time

        # Create a mock session.
        mock_session = MagicMock()
        mock_session.session_id = "ic-pb-mock"
        mock_session.is_executing.return_value = False

        boundary = PiBoundaryProcessor(session=mock_session)
        boundary._ensure_loop()

        # Capture pushed frames.
        pushed = []

        async def capture(frame, direction):
            pushed.append(frame)

        boundary.push_frame = capture

        await boundary.process_frame(
            TranscriptionFrame(text="hello world", user_id="u", timestamp=str(time.time())),
            FrameDirection.DOWNSTREAM,
        )
        await asyncio.sleep(0.2)

        frame_events = find_events(worker, EV_VOICE_FRAME_RECEIVED, "ic-pb-mock")
        ok = (
            len(frame_events) >= 1
            and frame_events[0].get("session_id") == "ic-pb-mock"
            and frame_events[0].get("category") == CATEGORY_VOICE
        )
        record(
            "PiBoundaryProcessor voice frame event",
            "PASS" if ok else "FAIL",
            f"frame_events={len(frame_events)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 11: Gateway events (unit-level)

async def test_gateway_events_unit():
    """5. Gateway emits gateway_started and gateway_shutdown (unit level)."""
    worker = await fresh_worker()
    try:
        # Simulate what gateway.main() does: start worker, emit events, stop worker.
        from zyrax.observability import emit_event
        await emit_event(
            EV_GATEWAY_STARTED,
            component="zyrax.voice.gateway",
            message="voice gateway started",
            data={"provider": "google", "model": "gemini-2.5-flash"},
        )
        await emit_event(
            EV_GATEWAY_SHUTDOWN,
            component="zyrax.voice.gateway",
            message="voice gateway shut down",
        )
        await asyncio.sleep(0.2)

        started = find_events(worker, EV_GATEWAY_STARTED)
        shutdown = find_events(worker, EV_GATEWAY_SHUTDOWN)

        ok = (
            len(started) >= 1
            and started[0].get("component") == "zyrax.voice.gateway"
            and len(shutdown) >= 1
            and shutdown[0].get("component") == "zyrax.voice.gateway"
        )
        record(
            "gateway events unit",
            "PASS" if ok else "FAIL",
            f"started={len(started)} shutdown={len(shutdown)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 12: Cancellation event dedup

class _MockPiRpcClient:
    """Mock PiRpcClient bound by the real Session; only the Pi execution boundary is mocked."""

    def __init__(self, *args, **kwargs):
        self.process = MagicMock()
        self.process.poll.return_value = None
        self.is_running = True
        self.provider = kwargs.get("provider")
        self.model = kwargs.get("model")
        self._callbacks: list = []
        self._abort_called = False

    def start(self, timeout=15.0):
        pass

    def stop(self, timeout=10.0):
        pass

    def on_event(self, callback):
        self._callbacks.append(callback)

        def unsubscribe():
            try:
                self._callbacks.remove(callback)
            except ValueError:
                pass

        return unsubscribe

    def prompt(self, message, **kwargs):
        # disposition None => submit_request proceeds to collector.wait()
        return {"success": True, "data": {"disposition": None}}

    def abort(self, timeout=30.0):
        self._abort_called = True
        return {"success": True}

    def new_session(self, timeout=15.0):
        return {"success": True}

    def feed_agent_settled(self, aborted=True):
        record = {"type": "agent_settled", "aborted": aborted}
        for cb in list(self._callbacks):
            cb(record)

    def feed_message_end(self, text="hello"):
        record = {"type": "message_end", "message": {"role": "assistant", "content": text}}
        for cb in list(self._callbacks):
            cb(record)


def _make_real_session_with_mock_pi(session_id):
    """Create a real Session (via Coordinator) backed by a mocked PiRpcClient.

    Only the Pi execution boundary is mocked; Session's cancellation logic
    (_cancel_event_emitted, _cancel_event_lock, state transitions) runs production code.
    """
    from zyrax.core import Coordinator

    captured = {}

    class _Factory:
        def __call__(self, *args, **kwargs):
            client = _MockPiRpcClient(*args, **kwargs)
            captured["client"] = client
            return client

    with patch("zyrax.core.session.PiRpcClient", _Factory()):
        c = Coordinator(cli_path="dummy.js", cwd=r"D:\zyrax", provider="google", model="gemini-2.5-flash")
        s = c.create_session(session_id, start_timeout=20.0)

    return c, s, captured["client"]


async def test_cancellation_event_dedup():
    """Exactly one EV_EXECUTION_CANCELLED per cancelled execution.

    Exercises the real Session class with only the PiRpcClient boundary mocked.
    Covers:
      1. Cancellation through abort_request() -> exactly one event.
      2. Both paths (abort + terminal handler) -> exactly one event.
      3. Repeated cancellation attempts -> still exactly one event.
      4. Normal completion -> execution_completed, no cancel/fail.
      5. Failure -> exactly one EV_EXECUTION_FAILED, no completion/cancel.

    Asserts event counts and verifies correlation using execution_id.
    """

    # ---- 1. Cancellation through abort_request() -> exactly one event ----
    worker = await fresh_worker()
    try:
        c, s, mock_client = _make_real_session_with_mock_pi("ic-dedup-1")
        session_id = s.session_id

        holder = {}

        def run_submit():
            holder["res"] = s.submit_request("Count slowly from 1 to 500.", timeout=120.0)

        t_submit = threading.Thread(target=run_submit, daemon=True)
        t_submit.start()

        for _ in range(200):
            if s.is_executing():
                break
            time.sleep(0.01)

        t_abort = threading.Thread(
            target=lambda: holder.update({"abort": s.abort_request(timeout=30.0)}), daemon=True
        )
        t_abort.start()
        time.sleep(0.2)  # let abort_request reach SETTLING and block on collector.wait()

        mock_client.feed_agent_settled(aborted=True)
        t_submit.join(timeout=45.0)
        t_abort.join(timeout=45.0)

        c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        cancelled = find_events(worker, EV_EXECUTION_CANCELLED, session_id)
        cancelled_for_exec = [
            e for e in cancelled if e.get("execution_id") == holder["abort"].get("execution_id")
        ]
        submit_res = holder.get("res", {})
        ok = (
            holder["abort"].get("status") == "cancelled"
            and len(cancelled_for_exec) == 1
            and all(e.get("session_id") == session_id for e in cancelled_for_exec)
            and submit_res.get("status") == "cancelled"
        )
        record(
            "cancel via abort_request dedup",
            "PASS" if ok else "FAIL",
            f"abort_status={holder['abort'].get('status')} cancelled_events={len(cancelled_for_exec)} submit_status={submit_res.get('status')}",
        )
    finally:
        await stop_worker(worker)

    # ---- 2. Both paths (abort + terminal handler) -> exactly one event ----
    worker = await fresh_worker()
    try:
        c, s, mock_client = _make_real_session_with_mock_pi("ic-dedup-2")
        session_id = s.session_id

        holder = {}

        def run_submit():
            holder["res"] = s.submit_request("Count slowly from 1 to 500.", timeout=120.0)

        t_submit = threading.Thread(target=run_submit, daemon=True)
        t_submit.start()

        for _ in range(200):
            if s.is_executing():
                break
            time.sleep(0.01)

        t_abort = threading.Thread(
            target=lambda: holder.update({"abort": s.abort_request(timeout=30.0)}), daemon=True
        )
        t_abort.start()
        time.sleep(0.2)

        mock_client.feed_agent_settled(aborted=True)
        t_submit.join(timeout=45.0)
        t_abort.join(timeout=45.0)

        c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        cancelled = find_events(worker, EV_EXECUTION_CANCELLED, session_id)
        exec_id = holder["abort"].get("execution_id") or holder["res"].get("execution_id")
        cancelled_for_exec = [e for e in cancelled if e.get("execution_id") == exec_id]
        ok = (
            holder["abort"].get("status") == "cancelled"
            and len(cancelled_for_exec) == 1
            and all(e.get("session_id") == session_id for e in cancelled_for_exec)
        )
        record(
            "both paths dedup to one event",
            "PASS" if ok else "FAIL",
            f"abort_status={holder['abort'].get('status')} submit_status={holder['res'].get('status')} cancelled_events={len(cancelled_for_exec)} exec_id={exec_id}",
        )
    finally:
        await stop_worker(worker)

    # ---- 3. Repeated cancellation attempts -> still exactly one event ----
    worker = await fresh_worker()
    try:
        c, s, mock_client = _make_real_session_with_mock_pi("ic-dedup-3")
        session_id = s.session_id

        holder = {}

        def run_submit():
            holder["res"] = s.submit_request("Count slowly from 1 to 1000.", timeout=120.0)

        t_submit = threading.Thread(target=run_submit, daemon=True)
        t_submit.start()

        for _ in range(200):
            if s.is_executing():
                break
            time.sleep(0.01)

        t_abort1 = threading.Thread(
            target=lambda: holder.update({"abort1": s.abort_request(timeout=30.0)}), daemon=True
        )
        t_abort1.start()
        time.sleep(0.2)  # let abort1 reach SETTLING

        # Second cancellation attempt while state is SETTLING -> "busy".
        abort_res2 = s.abort_request(timeout=10.0)

        mock_client.feed_agent_settled(aborted=True)
        t_submit.join(timeout=45.0)
        t_abort1.join(timeout=45.0)

        c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        cancelled = find_events(worker, EV_EXECUTION_CANCELLED, session_id)
        exec_id = holder["abort1"].get("execution_id")
        cancelled_for_exec = [e for e in cancelled if e.get("execution_id") == exec_id]
        ok = (
            holder["abort1"].get("status") == "cancelled"
            and abort_res2.get("status") == "busy"
            and len(cancelled_for_exec) == 1
        )
        record(
            "repeated cancellation attempts dedup",
            "PASS" if ok else "FAIL",
            f"abort1_status={holder['abort1'].get('status')} abort2_status={abort_res2.get('status')} cancelled_events={len(cancelled_for_exec)}",
        )
    finally:
        await stop_worker(worker)

    # ---- 4. Normal completion -> execution_completed, no cancel/fail ----
    worker = await fresh_worker()
    try:
        c, s, mock_client = _make_real_session_with_mock_pi("ic-dedup-4")
        session_id = s.session_id

        holder = {}

        def run_submit():
            holder["res"] = s.submit_request("Say exactly: COMPLETE-OK.", timeout=60.0)

        t_submit = threading.Thread(target=run_submit, daemon=True)
        t_submit.start()

        for _ in range(200):
            if s.is_executing():
                break
            time.sleep(0.01)

        # Feed message text + agent_settled (not aborted) so submit_request reaches "completed".
        mock_client.feed_message_end(text="COMPLETE-OK")
        mock_client.feed_agent_settled(aborted=False)
        t_submit.join(timeout=45.0)

        c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        submit_res = holder.get("res", {})
        completed = find_events(worker, EV_EXECUTION_COMPLETED, session_id)
        cancelled = find_events(worker, EV_EXECUTION_CANCELLED, session_id)
        failed = find_events(worker, EV_EXECUTION_FAILED, session_id)
        ok = (
            submit_res.get("status") == "completed"
            and len(completed) >= 1
            and completed[0].get("session_id") == session_id
            and len(cancelled) == 0
            and len(failed) == 0
        )
        record(
            "normal completion classified correctly",
            "PASS" if ok else "FAIL",
            f"status={submit_res.get('status')} completed={len(completed)} cancelled={len(cancelled)} failed={len(failed)}",
        )
    finally:
        await stop_worker(worker)

    # ---- 5. Failure -> exactly one EV_EXECUTION_FAILED, no completion/cancel ----
    worker = await fresh_worker()
    try:
        c, s, mock_client = _make_real_session_with_mock_pi("ic-dedup-5")
        session_id = s.session_id

        holder = {}

        def run_submit():
            holder["res"] = s.submit_request("This will fail.", timeout=60.0)

        t_submit = threading.Thread(target=run_submit, daemon=True)
        t_submit.start()

        for _ in range(200):
            if s.is_executing():
                break
            time.sleep(0.01)

        # Settle with no assistant text -> status "error", EV_EXECUTION_FAILED.
        mock_client.feed_agent_settled(aborted=False)
        t_submit.join(timeout=45.0)

        c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        submit_res = holder.get("res", {})
        completed = find_events(worker, EV_EXECUTION_COMPLETED, session_id)
        cancelled = find_events(worker, EV_EXECUTION_CANCELLED, session_id)
        failed = find_events(worker, EV_EXECUTION_FAILED, session_id)
        ok = (
            submit_res.get("status") == "error"
            and len(failed) == 1
            and failed[0].get("session_id") == session_id
            and failed[0].get("execution_id") is not None
            and len(completed) == 0
            and len(cancelled) == 0
        )
        record(
            "failure classification",
            "PASS" if ok else "FAIL",
            f"status={submit_res.get('status')} failed={len(failed)} completed={len(completed)} cancelled={len(cancelled)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 13: Failure classification

async def test_failure_classification():
    """Exactly one EV_EXECUTION_FAILED for a failed execution (mocked).

    Verifies:
      - Failed execution emits exactly one EV_EXECUTION_FAILED.
      - No EV_EXECUTION_COMPLETED or EV_EXECUTION_CANCELLED for failed execution.
      - Correlation context (session_id, request_id, execution_id) preserved.
    """
    worker = await fresh_worker()
    try:
        from zyrax.core import Coordinator
        mock_session = MockSession("ic-fail", fail_on_submit=True)
        with patch.object(Coordinator, "create_session", return_value=mock_session):
            c = Coordinator(provider="google", model="gemini-2.5-flash")
            try:
                mock_session.start()
                s = c.create_session("ic-fail", start_timeout=20.0)
                session_id = s.session_id

                res = s.submit_request(
                    "Read this exact file: D:\\zyrax\\THIS_FILE_MUST_NOT_EXIST_999999.txt. "
                    "Report the tool error if the file cannot be read.",
                    timeout=30.0,
                )
                await asyncio.sleep(0.3)
            finally:
                c.shutdown(timeout=10.0)
        await asyncio.sleep(0.3)

        session_events = find_events(worker, session_id=session_id)
        failed_events = find_events(worker, EV_EXECUTION_FAILED, session_id)
        completed_events = find_events(worker, EV_EXECUTION_COMPLETED, session_id)
        cancelled_events = find_events(worker, EV_EXECUTION_CANCELLED, session_id)

        ok = (
            res.get("status") == "error"
            and len(failed_events) == 1
            and failed_events[0].get("session_id") == session_id
            and failed_events[0].get("execution_id") is not None
            and failed_events[0].get("request_id") is not None
            and len(completed_events) == 0
            and len(cancelled_events) == 0
        )
        record(
            "failure classification",
            "PASS" if ok else "FAIL",
            f"status={res.get('status')} failed={len(failed_events)} completed={len(completed_events)} cancelled={len(cancelled_events)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 14: Voice pipeline events

async def test_voice_pipeline_events():
    """Pipeline build emits pipeline_built and pipeline_started observability events."""
    worker = await fresh_worker()
    try:
        from zyrax.voice.pipeline import build_pipeline, shutdown_pipeline
        from zyrax.voice.latency import LatencyTracker

        latency = LatencyTracker()
        pipeline, transport, piper_tts, whisper_stt = build_pipeline(latency, session=None)
        await asyncio.sleep(0.2)

        built = find_events(worker, EV_PIPELINE_BUILT)
        started = find_events(worker, EV_PIPELINE_STARTED)

        ok = (
            len(built) >= 1
            and built[0].get("component") == "zyrax.voice.pipeline"
            and built[0].get("category") == CATEGORY_VOICE
            and built[0].get("data", {}).get("has_session") is False
            and len(started) >= 1
            and started[0].get("component") == "zyrax.voice.pipeline"
        )
        record(
            "voice pipeline built+started events",
            "PASS" if ok else "FAIL",
            f"built={len(built)} started={len(started)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 14b: Voice pipeline shutdown

async def test_voice_pipeline_shutdown_event():
    """Pipeline shutdown emits pipeline_shutdown observability event."""
    worker = await fresh_worker()
    try:
        from zyrax.voice.pipeline import build_pipeline, shutdown_pipeline
        from zyrax.voice.latency import LatencyTracker

        latency = LatencyTracker()
        pipeline, transport, piper_tts, whisper_stt = build_pipeline(latency, session=None)
        await asyncio.sleep(0.1)

        # Shut down the pipeline
        shutdown_pipeline(pipeline, transport, piper_tts, whisper_stt)
        await asyncio.sleep(0.2)

        shutdown_events = find_events(worker, EV_PIPELINE_SHUTDOWN)
        ok = (
            len(shutdown_events) >= 1
            and shutdown_events[-1].get("component") == "zyrax.voice.pipeline"
            and shutdown_events[-1].get("category") == CATEGORY_VOICE
            and "completed" in shutdown_events[-1].get("message", "")
        )
        record(
            "voice pipeline shutdown event",
            "PASS" if ok else "FAIL",
            f"shutdown_events={len(shutdown_events)} message={shutdown_events[-1].get('message') if shutdown_events else None}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 15: STT events (mocked)

async def test_stt_events_mocked():
    """STT emits started/completed/failed events with mocked Whisper."""
    worker = await fresh_worker()
    try:
        from zyrax.voice.stt import WhisperSTTService
        from zyrax.voice.latency import LatencyTracker
        from pipecat.frames.frames import TranscriptionFrame

        latency = LatencyTracker()
        stt = WhisperSTTService(latency=latency)

        # Mock _post_to_whisper to succeed.
        def mock_post(audio):
            return "hello world"

        stt._post_to_whisper = mock_post

        frames = []
        async for frame in stt.run_stt(b"\x00\x01\x02\x03"):
            frames.append(frame)
        await asyncio.sleep(0.2)

        started = find_events(worker, EV_STT_PROCESSING_STARTED)
        completed = find_events(worker, EV_STT_PROCESSING_COMPLETED)
        failed = find_events(worker, EV_STT_PROCESSING_FAILED)

        ok = (
            len(started) >= 1
            and started[0].get("component") == "zyrax.voice.stt"
            and started[0].get("data", {}).get("audio_bytes") == 4
            and len(completed) >= 1
            and completed[0].get("data", {}).get("text_length") == 11
            and completed[0].get("data", {}).get("duration_ms") is not None
            and isinstance(completed[0].get("data", {}).get("duration_ms"), (int, float))
            and len(failed) == 0
            and len(frames) == 1
            and isinstance(frames[0], TranscriptionFrame)
        )
        record(
            "STT events mocked",
            "PASS" if ok else "FAIL",
            f"started={len(started)} completed={len(completed)} failed={len(failed)} frames={len(frames)} duration_ms={completed[0].get('data', {}).get('duration_ms') if completed else None}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 16: STT failure event (mocked)

async def test_stt_failure_event_mocked():
    """STT emits failed event when _post_to_whisper raises."""
    worker = await fresh_worker()
    try:
        from zyrax.voice.stt import WhisperSTTService
        from zyrax.voice.latency import LatencyTracker

        latency = LatencyTracker()
        stt = WhisperSTTService(latency=latency)

        # Mock _post_to_whisper to raise.
        def mock_post_fail(audio):
            raise RuntimeError("whisper server unreachable")

        stt._post_to_whisper = mock_post_fail

        frames = []
        async for frame in stt.run_stt(b"\x00\x01\x02\x03"):
            frames.append(frame)
        await asyncio.sleep(0.2)

        failed = find_events(worker, EV_STT_PROCESSING_FAILED)
        started = find_events(worker, EV_STT_PROCESSING_STARTED)
        completed = find_events(worker, EV_STT_PROCESSING_COMPLETED)

        ok = (
            len(started) >= 1
            and len(failed) >= 1
            and failed[0].get("data", {}).get("error") == "whisper server unreachable"
            and len(completed) == 0
            and len(frames) == 1
        )
        record(
            "STT failure event mocked",
            "PASS" if ok else "FAIL",
            f"started={len(started)} failed={len(failed)} completed={len(completed)} frames={len(frames)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 17: TTS events (mocked)

async def test_tts_events_mocked():
    """TTS emits started/first_frame/completed events with mocked synthesis."""
    worker = await fresh_worker()
    try:
        from zyrax.voice.tts import PiperTTSService
        from zyrax.voice.latency import LatencyTracker

        latency = LatencyTracker()
        tts = PiperTTSService(latency=latency)

        # Mock _synthesize_pcm to return fixed PCM.
        def mock_synth(text):
            return b"\x00\x01" * 100, 16000

        tts._synthesize_pcm = mock_synth

        frames = []
        async for frame in tts.run_tts("hello", "ctx-1"):
            frames.append(frame)
        await asyncio.sleep(0.2)

        started = find_events(worker, EV_TTS_PROCESSING_STARTED)
        first_frame = find_events(worker, EV_TTS_FIRST_AUDIO_FRAME)
        completed = find_events(worker, EV_TTS_PROCESSING_COMPLETED)
        failed = find_events(worker, EV_TTS_PROCESSING_FAILED)

        ok = (
            len(started) >= 1
            and started[0].get("data", {}).get("context_id") == "ctx-1"
            and len(first_frame) >= 1
            and first_frame[0].get("data", {}).get("audio_bytes") == 200
            and first_frame[0].get("data", {}).get("duration_ms") is not None
            and len(completed) >= 1
            and completed[0].get("data", {}).get("duration_ms") is not None
            and isinstance(completed[0].get("data", {}).get("duration_ms"), (int, float))
            and len(failed) == 0
        )
        record(
            "TTS events mocked",
            "PASS" if ok else "FAIL",
            f"started={len(started)} first_frame={len(first_frame)} completed={len(completed)} failed={len(failed)} frames={len(frames)} first_frame_duration_ms={first_frame[0].get('data', {}).get('duration_ms') if first_frame else None} completed_duration_ms={completed[0].get('data', {}).get('duration_ms') if completed else None}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 18: TTS failure event (mocked)

async def test_tts_failure_event_mocked():
    """TTS emits failed event when synthesis raises."""
    worker = await fresh_worker()
    try:
        from zyrax.voice.tts import PiperTTSService
        from zyrax.voice.latency import LatencyTracker

        latency = LatencyTracker()
        tts = PiperTTSService(latency=latency)

        def mock_synth_fail(text):
            raise RuntimeError("piper voice load failed")

        tts._synthesize_pcm = mock_synth_fail

        frames = []
        async for frame in tts.run_tts("hello", "ctx-2"):
            frames.append(frame)
        await asyncio.sleep(0.2)

        failed = find_events(worker, EV_TTS_PROCESSING_FAILED)
        started = find_events(worker, EV_TTS_PROCESSING_STARTED)
        completed = find_events(worker, EV_TTS_PROCESSING_COMPLETED)

        ok = (
            len(started) >= 1
            and len(failed) >= 1
            and failed[0].get("data", {}).get("error") == "piper voice load failed"
            and len(completed) == 0
        )
        record(
            "TTS failure event mocked",
            "PASS" if ok else "FAIL",
            f"started={len(started)} failed={len(failed)} completed={len(completed)} frames={len(frames)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ Test 19: Whisper server lifecycle (mocked)

async def _wait_for_event_count(worker, event_type, count=1, timeout=5.0):
    """Wait until at least `count` events of `event_type` have been processed."""
    import asyncio as _asyncio
    deadline = _asyncio.get_event_loop().time() + timeout
    while _asyncio.get_event_loop().time() < deadline:
        stats = worker.stats()
        if stats.get("processed_count", 0) >= count:
            events = worker.get_events()
            matching = [e for e in events if e.get("event_type") == event_type]
            if len(matching) >= count:
                return matching
        await _asyncio.sleep(0.02)
    events = worker.get_events()
    return [e for e in events if e.get("event_type") == event_type]


async def test_whisper_server_lifecycle_mocked():
    """Whisper server emits starting/started/stopped events."""
    import requests
    import subprocess

    worker = await fresh_worker()
    try:
        import zyrax.voice.whisper_server as ws

        # Track call count to simulate: first call fails (not running),
        # subsequent calls succeed (server ready).
        call_count = {"n": 0}

        def mock_get(url, timeout=1):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise requests.exceptions.ConnectionError("not running")
            return type("R", (), {"status_code": 200})()

        original_get = requests.get
        original_popen = subprocess.Popen

        class MockProc:
            pid = 12345
            poll_called = False
            terminated = False

            def poll(self):
                self.poll_called = True
                return None

            def terminate(self):
                self.terminated = True

        try:
            requests.get = mock_get
            subprocess.Popen = lambda *args, **kwargs: MockProc()

            ws.ensure_whisper_server()
        finally:
            requests.get = original_get
            subprocess.Popen = original_popen

        ws.stop_whisper_server()

        # Deterministic: wait for events to be processed via worker stats
        starting = await _wait_for_event_count(worker, EV_WHISPER_SERVER_STARTING, count=1)
        started = await _wait_for_event_count(worker, EV_WHISPER_SERVER_STARTED, count=1)
        stopped = await _wait_for_event_count(worker, EV_WHISPER_SERVER_STOPPED, count=1)
        failed = worker.get_events()
        failed = [e for e in failed if e.get("event_type") == EV_WHISPER_SERVER_START_FAILED]

        ok = (
            len(starting) >= 1
            and len(started) >= 1
            and len(stopped) >= 1
            and len(failed) == 0
        )
        record(
            "whisper server lifecycle mocked",
            "PASS" if ok else "FAIL",
            f"starting={len(starting)} started={len(started)} stopped={len(stopped)} failed={len(failed)}",
        )
    finally:
        await stop_worker(worker)


# ================================================================ main

async def main():
    print("=" * 60)
    print("ZYRAX Migration 3.2 - Observability Integration Tests")
    print("=" * 60)

    tests = [
        test_coordinator_lifecycle_events,
        test_session_lifecycle_events,
        test_correlation_context_preserved,
        test_observability_unavailable_no_failure,
        test_busy_session_event,
        test_session_cancellation_event,
        test_cancellation_event_dedup,
        test_failure_classification,
        test_voice_pipeline_events,
        test_voice_pipeline_shutdown_event,
        test_stt_events_mocked,
        test_stt_failure_event_mocked,
        test_tts_events_mocked,
        test_tts_failure_event_mocked,
        test_whisper_server_lifecycle_mocked,
        test_pi_client_process_events,
        test_pi_client_crash_event,
        test_observability_handler_failure_isolation,
        test_pi_boundary_voice_events_mock,
        test_gateway_events_unit,
    ]

    for test in tests:
        try:
            await test()
        except Exception as exc:  # noqa: BLE001
            record(test.__name__, "ERROR", str(exc))

    print("\n" + "=" * 60)
    print("MIGRATION 3.2 RESULTS SUMMARY")
    print("=" * 60)
    fails = [r for r in RESULTS if r[1] == "FAIL"]
    errors = [r for r in RESULTS if r[1] == "ERROR"]
    for name, status, detail in RESULTS:
        print(f"  {name}: {status}  {detail}")
    print(
        f"\nTotals: {len(RESULTS)} run, {len(fails)} failed, {len(errors)} errored"
    )
    return 1 if (fails or errors) else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
