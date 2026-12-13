"""Health check router for ZYRAX FastAPI gateway."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from zyrax.api.dependencies import get_coordinator
from zyrax.core.coordinator import Coordinator

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """Report backend readiness and active Pi session summary."""
    sessions = coordinator.list_sessions()
    return {
        "status": "ok",
        "runtime": "pi",
        "active_sessions": len(sessions),
        "sessions": sessions,
    }
