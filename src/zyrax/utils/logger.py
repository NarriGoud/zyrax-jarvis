"""Centralized structured logging for ZYRAX.

Loguru is configured once with a custom sink that enqueues records onto a
bounded queue. A background worker (LoggingWorker) drains the queue and
writes structured JSONL to disk. Main execution never blocks on logging,
disk I/O, formatting, or worker availability.

Records include: timestamp, level, session_id, request_id, execution_id,
component, message, and optional structured data. Secret values matching
known patterns (api_key, authorization, bearer, token, secret, password,
private_key, ...) are redacted before any output.
"""

from __future__ import annotations

import os
import re
import threading
from typing import Any, Dict, Optional

from loguru import logger as _loguru_logger

from .logging_worker import LoggingWorker

_SECRET_KEY_PATTERNS = (
    "api_key",
    "apikey",
    "authorization",
    "bearer",
    "token",
    "secret",
    "password",
    "passwd",
    "pwd",
    "private_key",
    "access_token",
    "refresh_token",
    "client_secret",
)
_SECRET_KEY_RE = re.compile("|".join(_SECRET_KEY_PATTERNS), re.IGNORECASE)
_SECRET_STRING_RE = re.compile(
    r"(?i)(api[_-]?key|authorization|bearer|token|secret|password|passwd|private_key|access_token|refresh_token|client_secret)\s*[:=]\s*\S+"
)

_HERE = os.path.abspath(__file__)
_PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_DEFAULT_LOG_DIR = os.path.join(_PROJECT_ROOT, "logs")
_DEFAULT_LOG_FILE = os.path.join(_DEFAULT_LOG_DIR, "zyrax.jsonl")
_DEFAULT_QUEUE_MAXSIZE = 10000

_configure_lock = threading.Lock()
_worker_lock = threading.Lock()
_configured = False
_worker: Optional[LoggingWorker] = None


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return _SECRET_STRING_RE.sub(
            lambda m: m.group(0).split("=")[0].split(":")[0] + "= ***REDACTED***",
            value,
        )
    if isinstance(value, dict):
        return {
            k: (
                "***REDACTED***"
                if _SECRET_KEY_RE.search(str(k))
                else _redact_value(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple, set)):
        return [_redact_value(v) for v in value]
    return value


def _redact_record(record: Dict[str, Any]) -> Dict[str, Any]:
    record = dict(record)
    record["message"] = _redact_value(record.get("message", ""))
    if record.get("data") is not None:
        record["data"] = _redact_value(record["data"])
    return record


def _ensure_worker(
    log_file: str = _DEFAULT_LOG_FILE, queue_maxsize: int = _DEFAULT_QUEUE_MAXSIZE
) -> LoggingWorker:
    global _worker
    with _worker_lock:
        if _worker is None or not _worker.is_alive:
            _worker = LoggingWorker(log_file=log_file, queue_maxsize=queue_maxsize)
            _worker.start()
        return _worker


def configure(
    log_file: str = _DEFAULT_LOG_FILE,
    level: str = "INFO",
    queue_maxsize: int = _DEFAULT_QUEUE_MAXSIZE,
) -> None:
    """Configure Loguru with a non-blocking sink that enqueues to the worker.

    Safe to call multiple times; subsequent calls are no-ops.
    """
    global _configured
    with _configure_lock:
        if _configured:
            return
        _loguru_logger.remove()
        worker = _ensure_worker(log_file=log_file, queue_maxsize=queue_maxsize)

        def sink(message) -> None:  # noqa: ANN001
            record = message.record
            extra = record.get("extra", {}) or {}
            entry: Dict[str, Any] = {
                "timestamp": record["time"].isoformat(),
                "level": record["level"].name,
                "component": extra.get("component", "zyrax"),
                "session_id": extra.get("session_id"),
                "request_id": extra.get("request_id"),
                "execution_id": extra.get("execution_id"),
                "message": record.get("message", ""),
                "data": extra.get("data"),
            }
            entry = _redact_record(entry)
            worker.enqueue(entry)

        _loguru_logger.add(
            sink,
            level=level,
            enqueue=False,
            backtrace=False,
            diagnose=False,
        )
        _configured = True


def get_logger(
    component: str = "zyrax",
    session_id: Optional[str] = None,
    request_id: Optional[str] = None,
    execution_id: Optional[str] = None,
):
    """Return a Loguru logger bound with component and optional correlation IDs."""
    if not _configured:
        configure()
    logger = _loguru_logger.bind(component=component)
    if session_id is not None:
        logger = logger.bind(session_id=session_id)
    if request_id is not None:
        logger = logger.bind(request_id=request_id)
    if execution_id is not None:
        logger = logger.bind(execution_id=execution_id)
    return logger


def stats() -> Dict[str, int]:
    """Return logging worker statistics (overflow/dropped counts, queue size)."""
    with _worker_lock:
        if _worker is None:
            return {"overflow_count": 0, "dropped_count": 0, "queue_size": 0}
        return _worker.stats()


def stop(timeout: float = 5.0) -> None:
    """Graceful shutdown: drain the logging queue and join the worker thread."""
    global _worker
    with _worker_lock:
        if _worker is not None:
            _worker.stop(timeout=timeout)
            _worker = None


__all__ = [
    "configure",
    "get_logger",
    "LoggingWorker",
    "stats",
    "stop",
]
