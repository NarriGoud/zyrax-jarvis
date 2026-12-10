"""ZYRAX Observability Worker package.

Provides a dedicated, lightweight, asynchronous observability worker that
is independent of the Logging Worker. Application components emit structured
events through the interface in :mod:`zyrax.observability.interface`.

Public API:
    get_observability_worker() -> ObservabilityWorker
    emit_event_sync(...) -> bool
    emit_event(...) -> bool (async)
    ObservabilityEvent
    ObservabilityWorker
"""

from zyrax.observability.events import (
    SCHEMA_VERSION,
    CATEGORY_SESSION,
    CATEGORY_REQUEST,
    CATEGORY_EXECUTION,
    CATEGORY_VOICE,
    CATEGORY_PI,
    CATEGORY_HEALTH,
    CATEGORY_GENERAL,
    EV_SESSION_CREATED,
    EV_SESSION_STARTED,
    EV_SESSION_CLOSED,
    EV_SESSION_REMOVED,
    EV_SESSION_FAILED,
    EV_REQUEST_SUBMITTED,
    EV_REQUEST_BUSY,
    EV_REQUEST_REJECTED,
    EV_EXECUTION_STARTED,
    EV_EXECUTION_COMPLETED,
    EV_EXECUTION_FAILED,
    EV_EXECUTION_CANCELLED,
    EV_EXECUTION_TIMEOUT,
    EV_VOICE_FRAME_RECEIVED,
    EV_VOICE_RESPONSE_EMITTED,
    EV_VOICE_CANCELLATION_REQUESTED,
    EV_VOICE_CANCELLATION_RESULT,
    EV_PI_PROCESS_STARTED,
    EV_PI_PROCESS_STOPPED,
    EV_PI_PROCESS_EXITED,
    EV_PI_STDERR,
    EV_PI_MALFORMED_JSONL,
    EV_HEALTH_CHECK,
    EV_OBSERVABILITY_OVERFLOW,
    EV_OBSERVABILITY_DROPPED,
    ObservabilityEvent,
)
from zyrax.observability.interface import (
    get_observability_worker,
    reset_observability_worker,
    emit_event_sync,
    emit_event,
    emit_session_event,
    emit_request_event,
    emit_execution_event,
    emit_voice_event,
    emit_pi_event,
)
from zyrax.observability.worker import ObservabilityWorker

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
    "ObservabilityWorker",
    "get_observability_worker",
    "reset_observability_worker",
    "emit_event_sync",
    "emit_event",
    "emit_session_event",
    "emit_request_event",
    "emit_execution_event",
    "emit_voice_event",
    "emit_pi_event",
]
