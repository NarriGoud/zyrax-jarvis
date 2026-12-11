"""Observability Worker public interface.

Provides a singleton worker accessor and convenience emit helpers so
application components can submit observability events without importing
or instantiating the worker directly.

Application components should use these helpers to emit events and
propagate correlation context (session_id, request_id, execution_id,
trace_id). They must not independently implement telemetry exporters,
metric aggregation, tracing backends, or observability storage.

The singleton worker is lazily created on first access. It is not started
automatically -- the application (e.g. the voice gateway or coordinator)
must call await worker.start() during initialization and await worker.stop()
during shutdown.
"""

from __future__ import annotations

import threading
from typing import Any, Dict, Optional

from zyrax.observability.events import (
    CATEGORY_GENERAL,
    CATEGORY_EXECUTION,
    CATEGORY_PI,
    CATEGORY_REQUEST,
    CATEGORY_SESSION,
    CATEGORY_VOICE,
    ObservabilityEvent,
)
from zyrax.observability.worker import ObservabilityWorker

_worker_lock = threading.Lock()
_worker: Optional[ObservabilityWorker] = None


def get_observability_worker(
    maxsize: int = 10000,
    max_stored_events: int = 10000,
) -> ObservabilityWorker:
    """Return the singleton ObservabilityWorker, creating it lazily.

    The worker is created but not started. Call
    ``await worker.start()`` before emitting events and
    ``await worker.stop()`` during application shutdown.
    """
    global _worker
    with _worker_lock:
        if _worker is None:
            _worker = ObservabilityWorker(
                maxsize=maxsize, max_stored_events=max_stored_events
            )
        return _worker


def reset_observability_worker() -> None:
    """Reset the singleton worker (primarily for testing)."""
    global _worker
    with _worker_lock:
        _worker = None


# ------------------------------------------------------------------ emit helpers


def emit_event_sync(
    event_type: str,
    component: str,
    message: str = "",
    data: Optional[Dict[str, Any]] = None,
    session_id: Optional[str] = None,
    request_id: Optional[str] = None,
    execution_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    category: str = CATEGORY_GENERAL,
    level: str = "INFO",
) -> bool:
    """Synchronously emit an observability event (fire-and-forget).

    Safe to call from any thread, including threads without a running
    asyncio event loop (e.g. Pi RPC stdout/stderr reader threads). The
    event is scheduled on the worker's event loop and processed
    asynchronously. Returns True if scheduled, False if the worker is
    not started.
    """
    worker = get_observability_worker()
    if not worker.is_started:
        return False
    event = ObservabilityEvent(
        event_type=event_type,
        component=component,
        message=message,
        data=data,
        session_id=session_id,
        request_id=request_id,
        execution_id=execution_id,
        trace_id=trace_id,
        category=category,
        level=level,
    )
    return worker.emit_sync(event)


async def emit_event(
    event_type: str,
    component: str,
    message: str = "",
    data: Optional[Dict[str, Any]] = None,
    session_id: Optional[str] = None,
    request_id: Optional[str] = None,
    execution_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    category: str = CATEGORY_GENERAL,
    level: str = "INFO",
) -> bool:
    """Asynchronously emit an observability event.

    Must be called from within a running asyncio event loop. Returns
    True if enqueued, False if dropped due to queue overflow or if the
    worker is not started.
    """
    worker = get_observability_worker()
    if not worker.is_started:
        return False
    event = ObservabilityEvent(
        event_type=event_type,
        component=component,
        message=message,
        data=data,
        session_id=session_id,
        request_id=request_id,
        execution_id=execution_id,
        trace_id=trace_id,
        category=category,
        level=level,
    )
    return await worker.emit(event)


# ------------------------------------------------------------------ category shortcuts


def emit_session_event(
    event_type: str,
    component: str,
    session_id: str,
    message: str = "",
    data: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> bool:
    """Emit a session-lifecycle event with session correlation."""
    return emit_event_sync(
        event_type=event_type,
        component=component,
        session_id=session_id,
        category=CATEGORY_SESSION,
        message=message,
        data=data,
        **kwargs,
    )


def emit_request_event(
    event_type: str,
    component: str,
    session_id: Optional[str] = None,
    request_id: Optional[str] = None,
    message: str = "",
    data: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> bool:
    """Emit a request-lifecycle event with session/request correlation."""
    return emit_event_sync(
        event_type=event_type,
        component=component,
        session_id=session_id,
        request_id=request_id,
        category=CATEGORY_REQUEST,
        message=message,
        data=data,
        **kwargs,
    )


def emit_execution_event(
    event_type: str,
    component: str,
    session_id: Optional[str] = None,
    request_id: Optional[str] = None,
    execution_id: Optional[str] = None,
    message: str = "",
    data: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> bool:
    """Emit an execution-lifecycle event with full correlation context."""
    return emit_event_sync(
        event_type=event_type,
        component=component,
        session_id=session_id,
        request_id=request_id,
        execution_id=execution_id,
        category=CATEGORY_EXECUTION,
        message=message,
        data=data,
        **kwargs,
    )


def emit_voice_event(
    event_type: str,
    component: str,
    session_id: Optional[str] = None,
    message: str = "",
    data: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> bool:
    """Emit a voice pipeline event."""
    return emit_event_sync(
        event_type=event_type,
        component=component,
        session_id=session_id,
        category=CATEGORY_VOICE,
        message=message,
        data=data,
        **kwargs,
    )


def emit_pi_event(
    event_type: str,
    component: str,
    session_id: Optional[str] = None,
    message: str = "",
    data: Optional[Dict[str, Any]] = None,
    **kwargs: Any,
) -> bool:
    """Emit a Pi RPC / subprocess event."""
    return emit_event_sync(
        event_type=event_type,
        component=component,
        session_id=session_id,
        category=CATEGORY_PI,
        message=message,
        data=data,
        **kwargs,
    )


__all__ = [
    "get_observability_worker",
    "reset_observability_worker",
    "emit_event_sync",
    "emit_event",
    "emit_session_event",
    "emit_request_event",
    "emit_execution_event",
    "emit_voice_event",
    "emit_pi_event",
    "ObservabilityWorker",
    "ObservabilityEvent",
]
