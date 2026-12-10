"""Structured observability event schema for ZYRAX.

Defines the canonical event shape emitted by application components and
consumed by the Observability Worker. Events carry correlation context
(session_id, request_id, execution_id, trace_id) so that voice pipeline,
Pi RPC session, and agent execution lifecycles can be traced end-to-end.

This module is independent of the Logging Worker (src/zyrax/utils/logger.py
and logging_worker.py). Logging records structured text messages; this
module records structured runtime events for metrics, tracing, and
observability processing.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# Schema version for forward compatibility.
SCHEMA_VERSION = 1

# Event category constants.
CATEGORY_SESSION = "session"
CATEGORY_REQUEST = "request"
CATEGORY_EXECUTION = "execution"
CATEGORY_VOICE = "voice"
CATEGORY_PI = "pi"
CATEGORY_HEALTH = "health"
CATEGORY_GENERAL = "general"

# Event type constants.
EV_SESSION_CREATED = "session_created"
EV_SESSION_STARTED = "session_started"
EV_SESSION_CLOSED = "session_closed"
EV_SESSION_REMOVED = "session_removed"
EV_SESSION_FAILED = "session_failed"

EV_REQUEST_SUBMITTED = "request_submitted"
EV_REQUEST_BUSY = "request_busy"
EV_REQUEST_REJECTED = "request_rejected"

EV_EXECUTION_STARTED = "execution_started"
EV_EXECUTION_COMPLETED = "execution_completed"
EV_EXECUTION_FAILED = "execution_failed"
EV_EXECUTION_CANCELLED = "execution_cancelled"
EV_EXECUTION_TIMEOUT = "execution_timeout"

EV_VOICE_FRAME_RECEIVED = "voice_frame_received"
EV_VOICE_RESPONSE_EMITTED = "voice_response_emitted"
EV_VOICE_CANCELLATION_REQUESTED = "voice_cancellation_requested"
EV_VOICE_CANCELLATION_RESULT = "voice_cancellation_result"

EV_PI_PROCESS_STARTED = "pi_process_started"
EV_PI_PROCESS_STOPPED = "pi_process_stopped"
EV_PI_PROCESS_EXITED = "pi_process_exited"
EV_PI_STDERR = "pi_stderr"
EV_PI_MALFORMED_JSONL = "pi_malformed_jsonl"

EV_HEALTH_CHECK = "health_check"

EV_OBSERVABILITY_OVERFLOW = "observability_overflow"
EV_OBSERVABILITY_DROPPED = "observability_dropped"


class ObservabilityEvent:
    """A single structured observability event.

    Attributes:
        timestamp: ISO-8601 UTC timestamp when the event was created.
        event_type: Category-specific event type string.
        component: Emitting component name (e.g. "zyrax.core.session").
        session_id: Optional session correlation ID.
        request_id: Optional request correlation ID.
        execution_id: Optional execution correlation ID.
        trace_id: Distributed trace ID (auto-generated if not provided).
        category: Event category constant.
        level: Severity level (INFO, WARNING, ERROR).
        message: Human-readable event description.
        data: Optional structured payload (dict).
    """

    def __init__(
        self,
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
    ) -> None:
        self.timestamp = datetime.now(timezone.utc).isoformat()
        self.event_type = event_type
        self.component = component
        self.session_id = session_id
        self.request_id = request_id
        self.execution_id = execution_id
        self.trace_id = trace_id or self._generate_trace_id()
        self.category = category
        self.level = level
        self.message = message
        self.data = data or {}

    @staticmethod
    def _generate_trace_id() -> str:
        return f"trace-{uuid.uuid4().hex[:16]}"

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a plain dict suitable for JSON or queue transport."""
        return {
            "schema_version": SCHEMA_VERSION,
            "timestamp": self.timestamp,
            "event_type": self.event_type,
            "component": self.component,
            "session_id": self.session_id,
            "request_id": self.request_id,
            "execution_id": self.execution_id,
            "trace_id": self.trace_id,
            "category": self.category,
            "level": self.level,
            "message": self.message,
            "data": self.data,
        }

    def __repr__(self) -> str:
        return (
            f"ObservabilityEvent("
            f"event_type={self.event_type!r}, "
            f"component={self.component!r}, "
            f"session_id={self.session_id!r}, "
            f"request_id={self.request_id!r}, "
            f"execution_id={self.execution_id!r}, "
            f"trace_id={self.trace_id!r})"
        )


__all__ = [
    "SCHEMA_VERSION",
    "CATEGORY_SESSION",
    "CATEGORY_REQUEST",
    "CATEGORY_EXECUTION",
    "CATEGORY_VOICE",
    "CATEGORY_PI",
    "CATEGORY_HEALTH",
    "CATEGORY_GENERAL",
    "EV_SESSION_CREATED",
    "EV_SESSION_STARTED",
    "EV_SESSION_CLOSED",
    "EV_SESSION_REMOVED",
    "EV_SESSION_FAILED",
    "EV_REQUEST_SUBMITTED",
    "EV_REQUEST_BUSY",
    "EV_REQUEST_REJECTED",
    "EV_EXECUTION_STARTED",
    "EV_EXECUTION_COMPLETED",
    "EV_EXECUTION_FAILED",
    "EV_EXECUTION_CANCELLED",
    "EV_EXECUTION_TIMEOUT",
    "EV_VOICE_FRAME_RECEIVED",
    "EV_VOICE_RESPONSE_EMITTED",
    "EV_VOICE_CANCELLATION_REQUESTED",
    "EV_VOICE_CANCELLATION_RESULT",
    "EV_PI_PROCESS_STARTED",
    "EV_PI_PROCESS_STOPPED",
    "EV_PI_PROCESS_EXITED",
    "EV_PI_STDERR",
    "EV_PI_MALFORMED_JSONL",
    "EV_HEALTH_CHECK",
    "EV_OBSERVABILITY_OVERFLOW",
    "EV_OBSERVABILITY_DROPPED",
    "ObservabilityEvent",
]
