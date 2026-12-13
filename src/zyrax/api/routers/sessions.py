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
    title: Optional[str] = None


@router.get("")
async def list_sessions(coordinator: Coordinator = Depends(get_coordinator)) -> dict:
    """List live and persisted Pi sessions."""
    return {
        "sessions": coordinator.list_sessions(),
        "persisted": coordinator.list_persisted_sessions(),
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_session(
    body: CreateSessionRequest | None = None,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Create and start a new persistent Pi RPC session."""
    req = body or CreateSessionRequest()
    try:
        session = coordinator.create_session(
            session_id=req.session_id,
            provider=req.provider,
            model=req.model,
            start=True,
            persistent=True,
            title=req.title,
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


@router.post("/{session_id}/resume")
async def resume_session(
    session_id: str,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Resume a persisted Pi session and return its native message history."""
    try:
        session = coordinator.resume_session(session_id)
        raw_resp = session.get_messages()
        messages = (raw_resp.get("data") or {}).get("messages") or raw_resp.get("messages") or []
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except PiRpcError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    return {
        "session_id": session.session_id,
        "state": session.state,
        "messages": messages,
    }


@router.delete("/{session_id}")
async def delete_session(
    session_id: str,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Permanently delete a session and its Pi history."""
    removed = coordinator.delete_session(session_id)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{session_id}' not found",
        )
    return {"status": "deleted", "session_id": session_id}
