"""
.memory_mcp/server.py

Stdio MCP server for Jarvis's long-term memory. Spawned directly by
OpenCode as a subprocess (no port, no separate process management needed).

Tools:
  - save_memory          -> append or dedup-update a memory record
  - search_memory        -> keyword + category filter over saved memories
  - list_recent_memories -> recency-sorted fetch, for session-start context

Storage: flat JSON file at .memory_mcp/jarvis_memory.json
"""

import json
import logging
import os
import sys
import tempfile

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from mcp.server.mcpserver import MCPServer

_PROJECT_ROOT = Path(__file__).resolve().parents[4]
MEMORY_FILE = Path(os.environ.get("ZYRAX_MEMORY_FILE") or (_PROJECT_ROOT / "data" / "memory.json"))
DEDUP_THRESHOLD = 0.85
logger = logging.getLogger(__name__)

mcp = MCPServer("memory")


@contextmanager
def _memory_file_lock(timeout: float = 10.0):
    """Cross-process file lock around read-modify-write on Windows."""
    MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    lock_path = MEMORY_FILE.with_suffix(".lock")
    deadline = time.monotonic() + timeout
    fh = open(lock_path, "a+b")
    try:
        while True:
            try:
                if sys.platform == "win32":
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Timed out waiting for memory lock: {lock_path}")
                time.sleep(0.02)
        yield
    finally:
        try:
            if sys.platform == "win32":
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        fh.close()


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------

def _load() -> dict:
    try:
        with MEMORY_FILE.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict) or not isinstance(data.get("memories"), list):
            raise ValueError("Memory store must contain a 'memories' list")
        return data
    except FileNotFoundError:
        return {"memories": []}
    except (json.JSONDecodeError, OSError, ValueError) as exc:
        if isinstance(exc, (json.JSONDecodeError, ValueError)) and MEMORY_FILE.exists():
            backup = MEMORY_FILE.with_name(f"{MEMORY_FILE.name}.corrupt-{uuid.uuid4().hex[:8]}")
            try:
                os.replace(MEMORY_FILE, backup)
                logger.error("Invalid memory store moved to %s: %s", backup, exc)
            except OSError:
                logger.exception("Could not preserve invalid memory store at %s", MEMORY_FILE)
        else:
            logger.exception("Could not read memory store at %s", MEMORY_FILE)
        return {"memories": []}


def _save(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("memories"), list):
        raise ValueError("Memory store must contain a 'memories' list")
    tmp_path: str | None = None
    try:
        MEMORY_FILE.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix=f".{MEMORY_FILE.name}.", suffix=".tmp", dir=MEMORY_FILE.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, MEMORY_FILE)
    except (OSError, TypeError, ValueError):
        logger.exception("Failed to persist memory store at %s", MEMORY_FILE)
        raise
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                logger.warning("Could not remove temporary memory file %s", tmp_path)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _find_duplicate(memories: list, content: str, category: str):
    norm_new = content.lower().strip()
    best_match = None
    best_score = 0.0
    for mem in memories:
        if mem.get("category") != category:
            continue
        norm_existing = mem["content"].lower().strip()
        score = SequenceMatcher(None, norm_new, norm_existing).ratio()
        if score >= DEDUP_THRESHOLD and score > best_score:
            best_score = score
            best_match = mem
    return best_match


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------

def _save_memory(args: dict) -> dict:
    with _memory_file_lock():
        return _save_memory_locked(args)


def _delete_memory(memory_id: str) -> bool:
    with _memory_file_lock():
        data = _load()
        memories = data.get("memories") or []
        remaining = [m for m in memories if m.get("id") != memory_id]
        if len(remaining) == len(memories):
            return False
        data["memories"] = remaining
        _save(data)
        return True


def _save_memory_locked(args: dict) -> dict:
    content = args["content"].strip()
    category = args.get("category", "other")
    confidence = float(args.get("confidence", 0.5))
    importance = float(args.get("importance", 0.5))
    source_session = args.get("source_session", "")

    data = _load()
    memories = data["memories"]

    dup = _find_duplicate(memories, content, category)
    if dup is not None:
        updated = False
        if confidence > dup.get("confidence", 0):
            dup["confidence"] = confidence
            updated = True
        if importance > dup.get("importance", 0):
            dup["importance"] = importance
            updated = True
        dup["last_accessed"] = _now()
        dup["access_count"] = dup.get("access_count", 0) + 1
        _save(data)
        return {"status": "updated_existing", "id": dup["id"], "changed": updated}

    record = {
        "id": f"mem_{uuid.uuid4().hex[:8]}",
        "content": content,
        "category": category,
        "confidence": confidence,
        "importance": importance,
        "source_session": source_session,
        "created_at": _now(),
        "last_accessed": _now(),
        "access_count": 0,
    }
    memories.append(record)
    _save(data)
    return {"status": "saved", "id": record["id"]}


MAX_MEMORY_LIMIT = 10
DEFAULT_MEMORY_LIMIT = 5
MAX_MEMORY_CONTENT_CHARS = 220
MAX_MEMORY_RESPONSE_CHARS = 1800


def _compact_memories(memories: list) -> list:
    """Return compact memory dicts bounded by per-item and total character budgets."""
    compact = []
    total_chars = 2  # []
    for mem in memories:
        content = str(mem.get("content", ""))
        if len(content) > MAX_MEMORY_CONTENT_CHARS:
            content = content[: MAX_MEMORY_CONTENT_CHARS - 3] + "..."
        item = {
            "id": mem.get("id", ""),
            "content": content,
            "category": mem.get("category", "fact"),
            "importance": mem.get("importance", 0.5),
            "created_at": mem.get("created_at", ""),
        }
        item_len = len(json.dumps(item, ensure_ascii=False)) + 2
        if compact and total_chars + item_len > MAX_MEMORY_RESPONSE_CHARS:
            break
        compact.append(item)
        total_chars += item_len
    return compact


def _search_memory(args: dict) -> list:
    query = args.get("query", "").lower().strip()
    category = args.get("category")
    limit = min(max(1, int(args.get("limit", DEFAULT_MEMORY_LIMIT))), MAX_MEMORY_LIMIT)

    data = _load()
    memories = data["memories"]

    results = []
    for mem in memories:
        if category and mem.get("category") != category:
            continue
        if query and query not in mem["content"].lower():
            continue
        results.append(mem)

    results.sort(key=lambda m: (m.get("importance", 0), m.get("created_at", "")), reverse=True)
    results = results[:limit]

    touched_ids = {m["id"] for m in results}
    if touched_ids:
        for mem in memories:
            if mem["id"] in touched_ids:
                mem["last_accessed"] = _now()
                mem["access_count"] = mem.get("access_count", 0) + 1
        _save(data)

    return _compact_memories(results)


def _list_recent(args: dict) -> list:
    limit = min(max(1, int(args.get("limit", DEFAULT_MEMORY_LIMIT))), MAX_MEMORY_LIMIT)
    data = _load()
    memories = sorted(data["memories"], key=lambda m: m.get("created_at", ""), reverse=True)
    return _compact_memories(memories[:limit])


# ---------------------------------------------------------------------------
# MCP wiring
# ---------------------------------------------------------------------------

@mcp.tool()
def save_memory(
    content: str,
    category: str,
    confidence: float,
    importance: float,
    source_session: str | None = None,
) -> str:
    """Save an important fact, preference, decision, or piece of context worth remembering across sessions."""
    result = _save_memory({
        "content": content,
        "category": category,
        "confidence": confidence,
        "importance": importance,
        "source_session": source_session,
    })
    return json.dumps(result, indent=2, ensure_ascii=False)


@mcp.tool()
def search_memory(
    query: str = "",
    category: str = "",
    limit: int = 10,
) -> str:
    """Retrieve relevant saved memories, optionally filtered by category or a query string."""
    result = _search_memory({"query": query, "category": category, "limit": limit})
    return json.dumps(result, indent=2, ensure_ascii=False)


@mcp.tool()
def list_recent_memories(limit: int = 10) -> str:
    """Get the most recently created memories, sorted by recency. Useful for session-start context."""
    result = _list_recent({"limit": limit})
    return json.dumps(result, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="stdio")
