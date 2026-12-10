"""Independent background logging worker.

Consumes structured log records from a bounded queue and writes JSONL to
disk. All I/O and formatting happen on the worker thread. The producer
never blocks on logging.

Overflow policy: drop-oldest. When the queue is full, the oldest record is
removed to make room for the newest, and an overflow counter is incremented.
If the queue remains full, the new record is dropped and a dropped counter
is incremented.

Failure isolation: every emit is wrapped in a catch-all. Worker errors are
written to stderr and never propagate to the caller. Logging failures cannot
crash or delay Pi or voice execution.
"""

from __future__ import annotations

import json
import os
import queue
import sys
import threading
from typing import Any, Dict, Optional, TextIO

_SENTINEL = object()


class LoggingWorker:
    """Background thread that drains a bounded queue and writes JSONL logs."""

    def __init__(self, log_file: str, queue_maxsize: int = 10000) -> None:
        self.log_file = log_file
        self.queue_maxsize = queue_maxsize
        self.queue: "queue.Queue[Optional[Dict[str, Any]]]" = queue.Queue(
            maxsize=queue_maxsize
        )
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._file: Optional[TextIO] = None
        self._file_lock = threading.Lock()
        self.overflow_count = 0
        self.dropped_count = 0
        self._stats_lock = threading.Lock()

    @property
    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        self._open_file()
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="zyrax-logging-worker", daemon=True
        )
        self._thread.start()

    def _open_file(self) -> None:
        log_dir = os.path.dirname(self.log_file)
        if log_dir and not os.path.isdir(log_dir):
            os.makedirs(log_dir, exist_ok=True)
        self._file = open(self.log_file, "a", encoding="utf-8")

    def enqueue(self, record: Dict[str, Any]) -> None:
        """Non-blocking enqueue. Never blocks the caller.

        Overflow policy: drop-oldest. If the queue is full, remove the oldest
        record to make room for the newest (increment overflow counter). If
        still unable to enqueue, drop the new record (increment dropped
        counter).
        """
        try:
            self.queue.put_nowait(record)
            return
        except queue.Full:
            pass

        with self._stats_lock:
            self.overflow_count += 1

        # Drop oldest to make room for the newest.
        try:
            self.queue.get_nowait()
        except queue.Empty:
            pass
        try:
            self.queue.put_nowait(record)
            return
        except queue.Full:
            with self._stats_lock:
                self.dropped_count += 1

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                record = self.queue.get(timeout=0.25)
            except queue.Empty:
                continue
            if record is _SENTINEL:
                break
            self._emit(record)

        # Drain remaining records on shutdown.
        while True:
            try:
                record = self.queue.get_nowait()
            except queue.Empty:
                break
            if record is _SENTINEL:
                continue
            self._emit(record)

        self._close_file()

    def _emit(self, record: Dict[str, Any]) -> None:
        try:
            line = json.dumps(record, ensure_ascii=False)
            with self._file_lock:
                if self._file is not None:
                    self._file.write(line + "\n")
                    self._file.flush()
        except Exception as exc:  # noqa: BLE001 - failure isolation
            try:
                sys.stderr.write(f"[zyrax logging worker] emit failed: {exc!r}\n")
                sys.stderr.flush()
            except Exception:
                pass

    def _close_file(self) -> None:
        with self._file_lock:
            if self._file is not None:
                try:
                    self._file.flush()
                    self._file.close()
                except Exception:
                    pass
                self._file = None

    def stats(self) -> Dict[str, int]:
        with self._stats_lock:
            return {
                "overflow_count": self.overflow_count,
                "dropped_count": self.dropped_count,
                "queue_size": self.queue.qsize(),
            }

    def stop(self, timeout: float = 5.0) -> None:
        """Graceful shutdown: signal stop, drain queue, flush, join thread."""
        self._stop.set()
        try:
            self.queue.put_nowait(_SENTINEL)
        except queue.Full:
            pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
        self._close_file()
