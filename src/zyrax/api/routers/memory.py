"""Memory API router (/api/memory) reusing ZYRAX Memory MCP storage & locking."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field

from zyrax.mcp.memory.server import _delete_memory, _load, _save_memory, _search_memory

router = APIRouter(prefix="/api/memory", tags=["memory"])

MemoryCategory = Literal[
    "preference",
    "fact",
    "decision",
    "project_state",
    "identity",
    "other",
]


class SaveMemoryRequest(BaseModel):
    content: str = Field(..., min_length=1)
    category: MemoryCategory = "fact"
    confidence: float = Field(default=0.9, ge=0.0, le=1.0)
    importance: float = Field(default=0.7, ge=0.0, le=1.0)
    source_session: Optional[str] = None


@router.get("")
def list_memories() -> dict:
    """Return all stored memories from D:\\zyrax\\data\\memory.json."""
    data = _load()
    memories = list(reversed(data.get("memories") or []))
    return {"memories": memories, "total": len(memories)}


@router.get("/search")
def search_memories(
    q: str = Query(default=""),
    category: str = Query(default=""),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict:
    """Search stored memories using Memory MCP's search logic."""
    results = _search_memory({"query": q, "category": category, "limit": limit})
    return {"memories": results, "total": len(results)}


@router.get("/stats")
def memory_stats() -> dict:
    """Return real memory statistics and honest unavailable states for unimplemented features."""
    data = _load()
    memories = data.get("memories") or []
    cats = sorted({m.get("category", "other") for m in memories if isinstance(m, dict)})
    return {
        "stored_memories": len(memories),
        "categories": cats,
        "indexed_files": None,
        "vector_index": "not_configured",
    }


@router.post("")
def create_memory(body: SaveMemoryRequest) -> dict:
    """Save a memory using Memory MCP's deduplicating, locked, atomic writer."""
    return _save_memory(body.model_dump())


@router.delete("/{memory_id}")
def delete_memory(memory_id: str) -> dict:
    """Delete a memory by ID using Memory MCP's locked, atomic writer."""
    if not _delete_memory(memory_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Memory '{memory_id}' not found",
        )
    return {"status": "deleted", "id": memory_id}
