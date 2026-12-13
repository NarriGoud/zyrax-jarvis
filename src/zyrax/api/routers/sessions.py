"""Session lifecycle router for ZYRAX FastAPI gateway."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel

from zyrax.api.dependencies import get_coordinator
from zyrax.core.coordinator import Coordinator
from zyrax.core.pi_client import PiRpcError

router = APIRouter(prefix="/sessions", tags=["sessions"])


class CreateSessionRequest(BaseModel):
    session_id: Optional[str] = None
    provider: Optional[str] = None
    model: Optional[str] = None


@router.get("")
async def list_sessions(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """List active live Pi sessions."""
    return {"sessions": coordinator.list_sessions()}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_session(
    body: CreateSessionRequest | None = None,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Create and start a new Pi RPC session."""
    req = body or CreateSessionRequest()
    try:
        session = coordinator.create_session(
            session_id=req.session_id,
            provider=req.provider,
            model=req.model,
            start=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except PiRpcError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return {
        "session_id": session.session_id,
        "state": session.state,
        "provider": session.client.provider,
        "model": session.client.model,
    }


@router.delete("/{session_id}")
async def delete_session(
    session_id: str,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Close a session and terminate its Pi subprocess."""
    removed = coordinator.close_session(session_id)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found",
        )
    return {"status": "closed", "session_id": session_id}
