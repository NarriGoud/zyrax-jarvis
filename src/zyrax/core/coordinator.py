"""ZYRAX Core session registry.

Creates and tracks ZYRAX sessions, each backed by one Pi RPC subprocess.
The coordinator is a thin coordinator: it owns session identity and lifecycle,
not agent reasoning.
"""

from __future__ import annotations

import os
import shutil
import threading
import uuid
from typing import Dict, Optional

from zyrax.core.session import Session
from zyrax.core.session_store import SessionRegistryStore
from zyrax.utils.logger import get_logger
from zyrax.observability import (
    CATEGORY_GENERAL,
    emit_event_sync,
    EV_COORDINATOR_STARTED,
    EV_COORDINATOR_SHUTDOWN,
    EV_SESSION_CREATED,
    EV_SESSION_REMOVED,
)

# Resolve the Pi CLI from the project's installed node_modules by default.
_HERE = os.path.abspath(__file__)
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_DEFAULT_CLI_PATH = os.path.join(
    _PROJECT_ROOT,
    "node_modules",
    "@earendil-works",
    "pi-coding-agent",
    "dist",
    "bundle",
    "cli.js",
)


class Coordinator:
    """Registry of ZYRAX sessions over Pi RPC subprocesses."""

    def __init__(
        self,
        cli_path: Optional[str] = None,
        cwd: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        component: str = "zyrax.core.coordinator",
    ) -> None:
        self.cli_path = cli_path or _DEFAULT_CLI_PATH
        self.cwd = cwd or _PROJECT_ROOT
        self.provider = provider
        self.model = model
        self.logger = get_logger(component=component)
        self.component = component
        self._sessions: Dict[str, Session] = {}
        self.session_dir = os.path.join(_PROJECT_ROOT, "data", "pi_sessions")
        self.store = SessionRegistryStore()
        self._lock = threading.Lock()
        emit_event_sync(
            EV_COORDINATOR_STARTED,
            component=component,
            message="ZYRAX Coordinator started",
            category=CATEGORY_GENERAL,
        )

    def create_session(
        self,
        session_id: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        start: bool = True,
        start_timeout: float = 15.0,
        persistent: bool = True,
        title: Optional[str] = None,
    ) -> Session:
        sid = session_id or f"session-{uuid.uuid4().hex[:12]}"
        with self._lock:
            if sid in self._sessions:
                raise ValueError(f"session {sid} already exists")
            session = Session(
                session_id=sid,
                cli_path=self.cli_path,
                cwd=self.cwd,
                provider=provider or self.provider,
                model=model or self.model,
                session_dir=self.session_dir if persistent else None,
                persistent_session=persistent,
            )
            self._sessions[sid] = session
        if start:
            session.start(timeout=start_timeout)
        if persistent:
            self.store.upsert(
                sid,
                title=title,
                pi_session_id=sid,
                cwd=self.cwd,
                provider=session.client.provider,
                model=session.client.model,
            )
        self.logger.info(
            "session_created",
            data={
                "event_type": "session_created",
                "session_id": sid,
                "provider": session.client.provider,
                "model": session.client.model,
            },
        )
        emit_event_sync(
            EV_SESSION_CREATED,
            component=self.component,
            session_id=sid,
            message="session created",
            data={"provider": session.client.provider, "model": session.client.model},
        )
        return session

    def get_session(self, session_id: str) -> Optional[Session]:
        with self._lock:
            return self._sessions.get(session_id)

    def resume_session(self, session_id: str, start_timeout: float = 15.0) -> Session:
        """Return live session or spawn & resume a persisted Pi session."""
        with self._lock:
            existing = self._sessions.get(session_id)
            if existing is not None:
                return existing
            meta = self.store.get(session_id)
            if meta is None:
                raise KeyError(f"Session '{session_id}' not found in persistent registry")
            session = Session(
                session_id=session_id,
                cli_path=self.cli_path,
                cwd=meta.get("cwd") or self.cwd,
                provider=meta.get("provider") or self.provider,
                model=meta.get("model") or self.model,
                session_dir=self.session_dir,
                persistent_session=True,
            )
            self._sessions[session_id] = session
        session.start(timeout=start_timeout)
        self.store.upsert(session_id)
        return session

    def list_persisted_sessions(self) -> list[dict]:
        """Return all persisted sessions enriched with live runtime status."""
        live = self.list_sessions()
        items = self.store.list_all()
        for item in items:
            sid = item["session_id"]
            item["active"] = sid in live
            item["state"] = live.get(sid, "inactive")
        return items

    def delete_session(self, session_id: str, timeout: float = 10.0) -> bool:
        """Close any live runtime and permanently delete persisted metadata & Pi session file."""
        self.close_session(session_id, timeout=timeout)
        removed = self.store.delete(session_id)
        if os.path.isdir(self.session_dir):
            for fname in os.listdir(self.session_dir):
                if session_id in fname and fname.endswith(".jsonl"):
                    try:
                        os.remove(os.path.join(self.session_dir, fname))
                    except OSError:
                        pass
        if session_id and ".." not in session_id and "/" not in session_id and "\\" not in session_id:
            uploads_root = os.path.abspath(os.path.join(os.path.dirname(self.session_dir), "uploads"))
            uploads_dir = os.path.abspath(os.path.join(uploads_root, session_id))
            if os.path.commonpath([uploads_root, uploads_dir]) == uploads_root and uploads_dir != uploads_root:
                if os.path.isdir(uploads_dir):
                    shutil.rmtree(uploads_dir, ignore_errors=True)
        return removed

    def list_sessions(self) -> Dict[str, str]:
        with self._lock:
            return {
                sid: (
                    "executing" if s.is_executing() else ("idle" if s.is_idle() else s.state)
                )
                for sid, s in self._sessions.items()
            }

    def close_session(self, session_id: str, timeout: float = 10.0) -> bool:
        with self._lock:
            session = self._sessions.pop(session_id, None)
        if session is None:
            return False
        session.close(timeout=timeout)
        self.logger.info(
            "session_removed",
            data={"event_type": "session_removed", "session_id": session_id},
        )
        emit_event_sync(
            EV_SESSION_REMOVED,
            component=self.component,
            session_id=session_id,
            message="session removed",
        )
        return True

    def close_all(self, timeout: float = 10.0) -> None:
        with self._lock:
            sessions = list(self._sessions.items())
            self._sessions.clear()
        for sid, session in sessions:
            try:
                session.close(timeout=timeout)
            except Exception as exc:  # pragma: no cover - best effort
                self.logger.warning(
                    "session_close_failed",
                    data={"event_type": "session_close_failed", "session_id": sid, "error": str(exc)},
                )

    def shutdown(self, timeout: float = 10.0) -> None:
        self.close_all(timeout=timeout)
        emit_event_sync(
            EV_COORDINATOR_SHUTDOWN,
            component=self.component,
            message="ZYRAX Coordinator shut down",
        )
        from zyrax.utils.logger import stop as stop_logging

        stop_logging(timeout=timeout)

