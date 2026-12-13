"""Persistent application-level session registry (D:\\zyrax\\data\\sessions.json).

Stores session metadata (session_id, title, timestamps, pi_session_id, cwd,
provider, model) with atomic JSON writes. Pi owns native conversation history.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


_HERE = os.path.abspath(__file__)
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_DEFAULT_SESSIONS_PATH = os.path.join(_PROJECT_ROOT, "data", "sessions.json")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class SessionRegistryStore:
    """Thread-safe, atomic JSON store for persistent ZYRAX session metadata."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or _DEFAULT_SESSIONS_PATH
        self._lock = threading.Lock()
        self._records: Dict[str, Dict[str, Any]] = {}
        self.load()

    def load(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            if not os.path.exists(self.path):
                self._records = {}
                return {}
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, dict) and isinstance(raw.get("sessions"), dict):
                    self._records = raw["sessions"]
                else:
                    self._records = {}
            except Exception:
                self._records = {}
            return dict(self._records)

    def list_all(self) -> List[Dict[str, Any]]:
        with self._lock:
            items = [dict(v) for v in self._records.values()]
        items.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        return items

    def get(self, session_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            rec = self._records.get(session_id)
            return dict(rec) if rec else None

    def upsert(
        self,
        session_id: str,
        *,
        title: Optional[str] = None,
        pi_session_id: Optional[str] = None,
        cwd: Optional[str] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            now = _now_iso()
            existing = self._records.get(session_id)
            if existing:
                if title is not None:
                    existing["title"] = title
                if pi_session_id is not None:
                    existing["pi_session_id"] = pi_session_id
                if cwd is not None:
                    existing["cwd"] = cwd
                if provider is not None:
                    existing["provider"] = provider
                if model is not None:
                    existing["model"] = model
                existing["updated_at"] = now
                rec = dict(existing)
            else:
                rec = {
                    "session_id": session_id,
                    "title": title or "New Agent Session",
                    "created_at": now,
                    "updated_at": now,
                    "pi_session_id": pi_session_id or session_id,
                    "cwd": cwd,
                    "provider": provider,
                    "model": model,
                }
                self._records[session_id] = rec
                rec = dict(rec)
            self._write_atomic()
            return rec

    def delete(self, session_id: str) -> bool:
        with self._lock:
            if session_id not in self._records:
                return False
            self._records.pop(session_id)
            self._write_atomic()
            return True

    def _write_atomic(self) -> None:
        parent = os.path.dirname(self.path)
        os.makedirs(parent, exist_ok=True)
        payload = json.dumps({"sessions": self._records}, indent=2) + "\n"
        fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".sessions_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.replace(tmp_path, self.path)
        except Exception:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
