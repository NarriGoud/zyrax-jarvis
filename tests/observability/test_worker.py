"""Migration 3.1 Observability Worker tests.

These tests verify the Observability Worker foundation against the
acceptance criteria:

  1. Worker starts and shuts down correctly.
  2. Events can be submitted asynchronously.
  3. Events are processed independently of application execution.
  4. Queue overflow is handled predictably.
  5. Worker failures do not crash the application.
  6. Session, request, and execution correlation context is preserved.
  7. Existing logging and Migration 2D acceptance tests remain unaffected.

Run:
  D:/zyrax/zyrax_env/Scripts/python.exe tests/observability/test_worker.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from zyrax.observability import (
    get_observability_worker,
    reset_observability_worker,
    ObservabilityEvent,
    ObservabilityWorker,
    emit_event_sync,
    emit_session_event,
    emit_request_event,
    emit_execution_event,
    CATEGORY_SESSION,
    CATEGORY_REQUEST,
    CATEGORY_EXECUTION,
    EV_SESSION_CREATED,
    EV_REQUEST_SUBMITTED,
    EV_EXECUTION_COMPLETED,
)
from zyrax.observability.events import ObservabilityEvent as OE

RESULTS = []


def record(name: str, status: str, detail: str = ""):
    RESULTS.append((name, status, detail))
    print(f"  [{name}]: {status}  {detail}")


# ------------------------------------------------------------------ helpers

async def fresh_worker(maxsize=100):
    """Create a fresh started worker for each test (resets singleton)."""
    reset_observability_worker()
    worker = get_observability_worker(maxsize=maxsize)
    await worker.start()
    return worker


async def stop_worker(worker):
    await worker.stop(timeout=5.0)


# ------------------------------------------------------------------ tests

async def test_worker_start_stop():
    """1. Worker starts and shuts down correctly."""
    worker = await fresh_worker()
    try:
        ok = worker.is_started and worker.loop is not None
        record("worker start", "PASS" if ok else "FAIL",
               f"is_started={worker.is_started} loop={worker.loop is not None}")
    finally:
        await stop_worker(worker)

    ok = not worker.is_started
    record("worker stop", "PASS" if ok else "FAIL",
           f"is_started={worker.is_started}")

    # Idempotent stop.
    await stop_worker(worker)
    record("worker stop idempotent", "PASS", "second stop did not raise")


async def test_emit_async():
    """2. Events can be submitted asynchronously."""
    worker = await fresh_worker()
    try:
        event = ObservabilityEvent(
            event_type="test.event",
            component="test.component",
            message="hello observability",
            session_id="s1",
            request_id="r1",
            execution_id="e1",
        )
        result = await worker.emit(event)
        # Give the worker a moment to process.
        await asyncio.sleep(0.1)
        events = worker.get_events()
        ok = (
            result is True
            and len(events) == 1
            and events[0]["event_type"] == "test.event"
            and events[0]["session_id"] == "s1"
        )
        record("emit async", "PASS" if ok else "FAIL",
               f"enqueued={result} stored={len(events)}")
    finally:
        await stop_worker(worker)


async def test_emit_sync_from_thread():
    """Events can be submitted synchronously from a non-async thread."""
    worker = await fresh_worker()
    submitted = {}

    def emit_from_thread():
        ev = ObservabilityEvent(
            event_type="thread.event",
            component="test.thread",
            session_id="s-thread",
        )
        submitted["ok"] = worker.emit_sync(ev)

    t = threading.Thread(target=emit_from_thread)
    t.start()
    t.join(timeout=5.0)

    await asyncio.sleep(0.2)
    events = worker.get_events()
    ok = (
        submitted.get("ok") is True
        and len(events) == 1
        and events[0]["event_type"] == "thread.event"
        and events[0]["session_id"] == "s-thread"
    )
    record("emit sync from thread", "PASS" if ok else "FAIL",
           f"scheduled={submitted.get('ok')} stored={len(events)}")
    await stop_worker(worker)


async def test_event_processing_independent():
    """3. Events are processed independently of application execution."""
    worker = await fresh_worker()
    processing_done = []
    all_processed = asyncio.Event()

    async def slow_handler(event):
        await asyncio.sleep(0.02)
        processing_done.append(event)
        if len(processing_done) >= 5:
            all_processed.set()

    worker.set_handler(slow_handler)

    # Emit multiple events quickly while the handler is slow.
    for i in range(5):
        await worker.emit(ObservabilityEvent(
            event_type=f"event.{i}",
            component="test",
            message=f"msg {i}",
        ))

    # Application continues doing other work while events process.
    # Wait for all handlers to complete (up to 5s).
    await asyncio.wait_for(all_processed.wait(), timeout=5.0)

    events = worker.get_events()
    ok = len(events) == 5 and len(processing_done) == 5
    record("events processed independently", "PASS" if ok else "FAIL",
           f"stored={len(events)} handled={len(processing_done)}")
    await stop_worker(worker)


async def test_queue_overflow():
    """4. Queue overflow is handled predictably (drop-oldest)."""
    reset_observability_worker()
    worker = get_observability_worker(maxsize=3)
    await worker.start()
    try:
        # Fill the queue to capacity.
        for i in range(3):
            await worker.emit(ObservabilityEvent(
                event_type=f"fill.{i}", component="test", message=f"fill {i}"
            ))

        # Queue is full; next emit should drop oldest.
        result = await worker.emit(ObservabilityEvent(
            event_type="overflow.1", component="test", message="overflow 1"
        ))

        stats = worker.stats()
        events = worker.get_events()

        # Should have enqueued (drop-oldest made room).
        enqueued = result is True
        overflowed = stats["overflow_count"] >= 1
        # Queue should still be at maxsize (3), not grow beyond.
        at_capacity = stats["queue_size"] <= 3

        record("queue overflow drop-oldest", "PASS" if (enqueued and overflowed and at_capacity) else "FAIL",
               f"enqueued={result} overflow_count={stats['overflow_count']} "
               f"dropped_count={stats['dropped_count']} queue_size={stats['queue_size']}")
    finally:
        await stop_worker(worker)


async def test_failure_isolation():
    """5. Worker failures do not crash the application."""
    worker = await fresh_worker()
    call_count = {"n": 0}

    async def failing_handler(event):
        call_count["n"] += 1
        if call_count["n"] == 1:
            raise RuntimeError("handler boom")

    worker.set_handler(failing_handler)

    # Emit an event that will fail in the handler.
    await worker.emit(ObservabilityEvent(
        event_type="fail.test", component="test", message="will fail"
    ))
    await asyncio.sleep(0.2)

    # Emit another event to verify worker is still alive.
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
    record("worker failure isolation", "PASS" if ok else "FAIL",
           f"processed={stats['processed_count']} stored={len(events)} started={worker.is_started}")
    await stop_worker(worker)


async def test_correlation_context_preserved():
    """6. Session, request, and execution correlation context is preserved."""
    worker = await fresh_worker()
    try:
        await worker.emit(ObservabilityEvent(
            event_type=EV_SESSION_CREATED,
            component="zyrax.core.coordinator",
            session_id="session-abc123",
            message="session created",
            category=CATEGORY_SESSION,
            data={"provider": "google", "model": "gemini-2.5-flash"},
        ))
        await worker.emit(ObservabilityEvent(
            event_type=EV_REQUEST_SUBMITTED,
            component="zyrax.core.session",
            session_id="session-abc123",
            request_id="req-def456",
            execution_id="exec-ghi789",
            message="request submitted",
            category=CATEGORY_REQUEST,
            data={"input_channel": "voice", "prompt_length": 42},
        ))
        await worker.emit(ObservabilityEvent(
            event_type=EV_EXECUTION_COMPLETED,
            component="zyrax.core.session",
            session_id="session-abc123",
            request_id="req-def456",
            execution_id="exec-ghi789",
            message="execution completed",
            category=CATEGORY_EXECUTION,
            data={"status": "completed", "output_length": 100},
        ))
        await asyncio.sleep(0.2)

        events = worker.get_events()
        ok = (
            len(events) == 3
            and events[0]["session_id"] == "session-abc123"
            and events[0]["request_id"] is None
            and events[0]["execution_id"] is None
            and events[1]["session_id"] == "session-abc123"
            and events[1]["request_id"] == "req-def456"
            and events[1]["execution_id"] == "exec-ghi789"
            and events[2]["session_id"] == "session-abc123"
            and events[2]["request_id"] == "req-def456"
            and events[2]["execution_id"] == "exec-ghi789"
            and all("trace_id" in e and e["trace_id"] for e in events)
            and all(e["timestamp"] for e in events)
        )
        record("correlation context preserved", "PASS" if ok else "FAIL",
               f"events={len(events)} trace_ids={[e.get('trace_id') for e in events]}")
    finally:
        await stop_worker(worker)


async def test_emit_sync_interface():
    """emit_event_sync convenience function works from sync context."""
    reset_observability_worker()
    worker = get_observability_worker()
    await worker.start()
    try:
        ok = emit_event_sync(
            event_type="interface.test",
            component="test.interface",
            session_id="s-iface",
            request_id="r-iface",
            execution_id="e-iface",
            message="via interface",
        )
        await asyncio.sleep(0.2)
        events = worker.get_events()
        ok = ok and len(events) == 1 and events[0]["session_id"] == "s-iface"
        record("emit_event_sync interface", "PASS" if ok else "FAIL",
               f"scheduled={ok} stored={len(events)}")
    finally:
        await stop_worker(worker)


async def test_session_request_execution_shortcuts():
    """Category shortcuts emit events with correct correlation fields."""
    reset_observability_worker()
    worker = get_observability_worker()
    await worker.start()
    try:
        emit_session_event(EV_SESSION_CREATED, "zyrax.core.coordinator",
                           session_id="s-shortcut")
        emit_request_event(EV_REQUEST_SUBMITTED, "zyrax.core.session",
                           session_id="s-shortcut", request_id="r-shortcut")
        emit_execution_event(EV_EXECUTION_COMPLETED, "zyrax.core.session",
                             session_id="s-shortcut", request_id="r-shortcut",
                             execution_id="e-shortcut")
        await asyncio.sleep(0.2)

        events = worker.get_events()
        ok = (
            len(events) == 3
            and events[0]["category"] == CATEGORY_SESSION
            and events[0]["session_id"] == "s-shortcut"
            and events[1]["category"] == CATEGORY_REQUEST
            and events[1]["session_id"] == "s-shortcut"
            and events[1]["request_id"] == "r-shortcut"
            and events[2]["category"] == CATEGORY_EXECUTION
            and events[2]["session_id"] == "s-shortcut"
            and events[2]["request_id"] == "r-shortcut"
            and events[2]["execution_id"] == "e-shortcut"
        )
        record("category shortcuts", "PASS" if ok else "FAIL",
               f"events={len(events)} categories={[e.get('category') for e in events]}")
    finally:
        await stop_worker(worker)


async def test_trace_id_auto_generated():
    """trace_id is auto-generated when not provided."""
    worker = await fresh_worker()
    try:
        await worker.emit(ObservabilityEvent(
            event_type="trace.test", component="test", message="no trace id"
        ))
        await asyncio.sleep(0.1)
        events = worker.get_events()
        ok = (
            len(events) == 1
            and events[0]["trace_id"] is not None
            and events[0]["trace_id"].startswith("trace-")
            and len(events[0]["trace_id"]) > 6
        )
        record("trace id auto-generated", "PASS" if ok else "FAIL",
               f"trace_id={events[0].get('trace_id')}")
    finally:
        await stop_worker(worker)


async def test_stats_tracking():
    """Worker stats reflect overflow, dropped, and processed counts."""
    worker = await fresh_worker()
    try:
        for i in range(5):
            await worker.emit(ObservabilityEvent(
                event_type=f"stats.{i}", component="test"
            ))
        await asyncio.sleep(0.1)
        stats = worker.stats()
        ok = (
            stats["processed_count"] == 5
            and stats["overflow_count"] == 0
            and stats["dropped_count"] == 0
            and stats["started"] is True
        )
        record("stats tracking", "PASS" if ok else "FAIL",
               f"processed={stats['processed_count']} overflow={stats['overflow_count']} "
               f"dropped={stats['dropped_count']}")
    finally:
        await stop_worker(worker)


async def test_sync_emit_when_not_started():
    """emit_sync returns False when worker is not started."""
    reset_observability_worker()
    worker = get_observability_worker()
    # Do not start.
    ev = ObservabilityEvent(event_type="nostart", component="test")
    ok = worker.emit_sync(ev) is False
    record("emit sync when not started", "PASS" if ok else "FAIL",
           f"returned={worker.emit_sync(ev)}")
    await stop_worker(worker)


# ------------------------------------------------------------------ main

async def main():
    print("=" * 60)
    print("ZYRAX Migration 3.1 - Observability Worker Tests")
    print("=" * 60)

    tests = [
        test_worker_start_stop,
        test_emit_async,
        test_emit_sync_from_thread,
        test_event_processing_independent,
        test_queue_overflow,
        test_failure_isolation,
        test_correlation_context_preserved,
        test_emit_sync_interface,
        test_session_request_execution_shortcuts,
        test_trace_id_auto_generated,
        test_stats_tracking,
        test_sync_emit_when_not_started,
    ]

    for test in tests:
        try:
            await test()
        except Exception as exc:  # noqa: BLE001
            record(test.__name__, "ERROR", str(exc))

    print("\n" + "=" * 60)
    print("MIGRATION 3.1 RESULTS SUMMARY")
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
