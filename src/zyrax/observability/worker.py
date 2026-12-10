"""Observability Worker for ZYRAX.

A dedicated, lightweight, asynchronous worker that processes structured
observability events emitted by application components. Completely
independent of the Logging Worker (src/zyrax/utils/logger.py and
logging_worker.py) -- logging records structured text messages; this
worker records structured runtime events for metrics, tracing, and
observability processing.

Architecture:

    Application components -> emit_event() -> ObservabilityWorker.queue
                                         -> background task -> _process()
                                                              -> handler / storage

Design principles:
- Non-blocking emission: emit() uses put_nowait with drop-oldest overflow.
- Asynchronous processing: background asyncio task drains the queue.
- Failure isolation: every event is wrapped in try/except; worker errors
  never propagate to callers and cannot interrupt voice processing or
  agent execution.
- Graceful startup/shutdown: sentinel-based shutdown drains the queue.
- Thread-safe sync emission: emit_sync() schedules on the worker's event
  loop from non-async contexts (e.g. PiRpcClient reader threads).
"""

from __future__ import annotations

import asyncio
import threading
from typing import Any, Callable, Dict, List, Optional

from zyrax.observability.events import ObservabilityEvent

_SENTINEL = object()


class ObservabilityWorker:
    """Background worker that drains a bounded event queue and processes
    observability events.

    The worker is async-native: start() and stop() are async, emit() is
    async, and a background asyncio task performs processing. A sync
    emit_sync() method is provided for callers running on threads without
    an event loop (e.g. Pi RPC stdout/stderr reader threads).
    """

    def __init__(
        self,
        maxsize: int = 10000,
        max_stored_events: int = 10000,
    ) -> None:
        self.maxsize = maxsize
        self.max_stored_events = max_stored_events
        self._queue: "asyncio.Queue[Optional[Any]]" = asyncio.Queue(maxsize=maxsize)
        self._task: Optional[asyncio.Task] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._started = False
        self._start_lock = threading.Lock()

        # Statistics.
        self.overflow_count = 0
        self.dropped_count = 0
        self.processed_count = 0
        self._stats_lock = threading.Lock()

        # User-provided event handler callback.
        self._handler: Optional[Callable[[Dict[str, Any]], None]] = None
        self._handler_lock = threading.Lock()

        # Recently stored events (bounded) for testing / query.
        self._stored_events: List[Dict[str, Any]] = []
        self._stored_lock = threading.Lock()

    # ------------------------------------------------------------------ lifecycle

    async def start(self) -> None:
        """Start the background processing task.

        Must be called from within a running asyncio event loop.
        Safe to call multiple times; subsequent calls are no-ops.
        """
        with self._start_lock:
            if self._started:
                return
            self._loop = asyncio.get_running_loop()
            self._task = asyncio.create_task(self._run(), name="zyrax-observability-worker")
            self._started = True

    async def stop(self, timeout: float = 5.0) -> None:
        """Graceful shutdown: signal stop, drain queue, flush, join task.

        Events already enqueued are processed before the worker exits.
        """
        with self._start_lock:
            if not self._started:
                return
            self._started = False

        self._put_sentinel()

        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=timeout)
            except asyncio.TimeoutError:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
                except Exception:
                    pass
            self._task = None

    # ------------------------------------------------------------------ emission

    async def emit(self, event: ObservabilityEvent) -> bool:
        """Non-blocking async emission with drop-oldest overflow.

        Returns True if the event was enqueued, False if it was dropped
        because the queue remained full after dropping the oldest event.
        """
        try:
            self._queue.put_nowait(event)  # type: ignore[arg-type]
            return True
        except asyncio.QueueFull:
            with self._stats_lock:
                self.overflow_count += 1

            # Drop oldest to make room for the newest.
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            try:
                self._queue.put_nowait(event)  # type: ignore[arg-type]
                return True
            except asyncio.QueueFull:
                with self._stats_lock:
                    self.dropped_count += 1
                return False

    def emit_sync(self, event: ObservabilityEvent) -> bool:
        """Thread-safe synchronous emission for non-async contexts.

        Schedules the event on the worker's event loop via
        asyncio.run_coroutine_threadsafe and returns immediately. Truly
        non-blocking: the caller never waits on the worker.

        Returns False if the worker is not started or its loop is not
        running (event is silently dropped).
        """
        loop = self._loop
        if loop is None or not loop.is_running():
            return False
        try:
            asyncio.run_coroutine_threadsafe(self.emit(event), loop)
        except Exception:
            return False
        return True

    def _put_sentinel(self) -> None:
        """Enqueue the shutdown sentinel, making room if necessary."""
        try:
            self._queue.put_nowait(_SENTINEL)  # type: ignore[arg-type]
            return
        except asyncio.QueueFull:
            pass
        try:
            self._queue.get_nowait()
        except asyncio.QueueEmpty:
            pass
        try:
            self._queue.put_nowait(_SENTINEL)  # type: ignore[arg-type]
        except asyncio.QueueFull:
            pass

    # ------------------------------------------------------------------ processing

    async def _run(self) -> None:
        """Background task: drain the queue and process each event."""
        while True:
            item = await self._queue.get()
            if item is _SENTINEL:
                break
            try:
                await self._process(item)
            except Exception:
                # Failure isolation: event processing errors never propagate
                # to the queue drain loop or to application code.
                pass

    async def _process(self, item: Any) -> None:
        """Process a single event: count, store, dispatch to handler."""
        if isinstance(item, ObservabilityEvent):
            event_dict = item.to_dict()
        else:
            event_dict = dict(item) if isinstance(item, dict) else {"event": item}

        with self._stats_lock:
            self.processed_count += 1

        # Store a bounded copy for testing / query.
        with self._stored_lock:
            self._stored_events.append(event_dict)
            if len(self._stored_events) > self.max_stored_events:
                self._stored_events.pop(0)

        # Dispatch to user-provided handler (if any).
        with self._handler_lock:
            handler = self._handler
        if handler is not None:
            try:
                if asyncio.iscoroutinefunction(handler):
                    await handler(event_dict)
                else:
                    handler(event_dict)
            except Exception:
                # Handler failures are isolated from the worker.
                pass

    # ------------------------------------------------------------------ handler / query

    def set_handler(self, handler: Optional[Callable[[Dict[str, Any]], None]]) -> None:
        """Register a synchronous or async event handler callback."""
        with self._handler_lock:
            self._handler = handler

    def get_events(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Return a copy of recently stored events (most recent last)."""
        with self._stored_lock:
            events = list(self._stored_events)
        if limit is not None:
            return events[-limit:]
        return events

    def clear_events(self) -> None:
        """Clear stored events (primarily for testing)."""
        with self._stored_lock:
            self._stored_events.clear()

    def stats(self) -> Dict[str, Any]:
        """Return worker statistics (overflow, dropped, processed, queue size)."""
        with self._stats_lock:
            return {
                "overflow_count": self.overflow_count,
                "dropped_count": self.dropped_count,
                "processed_count": self.processed_count,
                "queue_size": self._queue.qsize(),
                "stored_events": len(self._stored_events),
                "started": self._started,
            }

    @property
    def is_started(self) -> bool:
        return self._started

    @property
    def loop(self) -> Optional[asyncio.AbstractEventLoop]:
        return self._loop


__all__ = [
    "ObservabilityWorker",
]
