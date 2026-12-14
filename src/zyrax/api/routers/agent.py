"""Agent execution, SSE streaming, cancellation, and approval router."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from zyrax.api.dependencies import get_coordinator
from zyrax.api.routers.attachments import resolve_session_attachments
from zyrax.api.routers.pi_settings import _agent_specs
from zyrax.core.coordinator import Coordinator
from zyrax.core.pi_client import PiRpcError
from zyrax.core.session import SessionBusyError

router = APIRouter(prefix="/api/agent", tags=["agent"])


class AgentRunRequest(BaseModel):
    sessionId: str
    prompt: str
    attachments: List[str] = Field(default_factory=list)
    agentId: Optional[str] = None
    model: Optional[str] = None
    effort: Optional[str] = None
    approvalMode: Optional[str] = None


class AgentAbortRequest(BaseModel):
    sessionId: str


class AgentApproveRequest(BaseModel):
    sessionId: str
    approvalId: str
    approved: bool


def _translate_pi_event(record: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Translate a raw Pi JSONL event into the ZYRAX frontend SSE contract."""
    rtype = record.get("type")

    if rtype == "message_update":
        ame = record.get("assistantMessageEvent") or {}
        etype = ame.get("type")
        if etype == "text_delta":
            delta = ame.get("delta", "")
            if isinstance(delta, str) and delta:
                return {"type": "text_delta", "text": delta}
        elif etype == "thinking_delta":
            delta = ame.get("delta", "")
            if isinstance(delta, str) and delta:
                return {"type": "thinking_delta", "text": delta}
        elif etype == "error":
            err = ame.get("error") or {}
            return {"type": "error", "error": err.get("reason") or str(err)}
        return None

    if rtype == "tool_execution_start":
        return {
            "type": "tool_call",
            "tool": {
                "id": record.get("toolCallId"),
                "name": record.get("toolName"),
                "args": record.get("args"),
                "status": "running",
            },
        }

    if rtype == "tool_execution_update":
        return {
            "type": "tool_call",
            "tool": {
                "id": record.get("toolCallId"),
                "name": record.get("toolName"),
                "result": record.get("partialResult"),
                "status": "running",
            },
        }

    if rtype == "tool_execution_end":
        is_error = bool(record.get("isError", False))
        return {
            "type": "tool_call",
            "tool": {
                "id": record.get("toolCallId"),
                "name": record.get("toolName"),
                "result": record.get("result"),
                "isError": is_error,
                "status": "error" if is_error else "completed",
            },
        }

    if rtype == "extension_error":
        return {"type": "error", "error": record.get("error", "Unknown extension error")}

    if rtype == "process_exited":
        return {
            "type": "error",
            "error": f"Pi subprocess exited unexpectedly (code={record.get('exit_code')})",
        }

    if rtype == "agent_settled":
        return {
            "type": "done",
            "aborted": bool(record.get("aborted", False)),
            "usage": record.get("usage"),
        }

    return None


@router.post("/run")
async def run_agent(
    body: AgentRunRequest,
    request: Request,
    coordinator: Coordinator = Depends(get_coordinator),
):
    """Forward a prompt to Pi and stream runtime events via SSE."""
    session = coordinator.get_session(body.sessionId)
    if session is None:
        try:
            session = coordinator.resume_session(body.sessionId)
        except KeyError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Session '{body.sessionId}' not found",
            )
    coordinator.store.upsert(body.sessionId)
    if session.is_executing():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Session '{body.sessionId}' is already executing",
        )

    mode = (body.approvalMode or "ask").strip().lower()
    if mode not in {"ask", "edits", "full"}:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid approvalMode '{body.approvalMode}'. Must be 'ask', 'edits', or 'full'.",
        )
    session.approval_mode = mode

    resolved_agent: Optional[Dict[str, Any]] = None
    if body.agentId:
        agents = _agent_specs(coordinator)
        resolved_agent = next((a for a in agents if a["id"] == body.agentId), None)
        if resolved_agent is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Unknown agent '{body.agentId}'",
            )

    images, text_blocks = resolve_session_attachments(
        coordinator, body.sessionId, body.attachments
    )
    effective_prompt = body.prompt
    if text_blocks:
        joined = "\n\n".join(text_blocks)
        effective_prompt = f"{body.prompt}\n\n{joined}" if body.prompt else joined

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[Optional[Dict[str, Any]]] = asyncio.Queue()

    def _on_pi_event(record: Dict[str, Any]) -> None:
        if record.get("type") == "extension_ui_request" and record.get("method") == "confirm":
            req_id = record.get("id")
            if req_id and session.is_approval_pending(req_id):
                tool_name = "unknown"
                tool_args: Dict[str, Any] = {}
                try:
                    parsed = json.loads(record.get("message") or "{}")
                    if isinstance(parsed, dict):
                        tool_name = str(parsed.get("toolName") or tool_name)
                        if isinstance(parsed.get("input"), dict):
                            tool_args = parsed["input"]
                except Exception:
                    pass
                loop.call_soon_threadsafe(
                    queue.put_nowait,
                    {
                        "type": "approval_required",
                        "requestId": req_id,
                        "sessionId": session.session_id,
                        "toolName": tool_name,
                        "args": tool_args,
                        "status": "pending",
                    },
                )
            return
        translated = _translate_pi_event(record)
        if translated is not None:
            loop.call_soon_threadsafe(queue.put_nowait, translated)

    unsubscribe = session.client.on_event(_on_pi_event)

    async def _run_in_thread() -> None:
        try:
            if resolved_agent is not None:
                ag_provider = (resolved_agent.get("provider") or "").strip()
                ag_model = (resolved_agent.get("model") or "").strip()
                ag_thinking = (resolved_agent.get("thinkingLevel") or "").strip()
                if ag_provider and ag_model:
                    await asyncio.to_thread(session.client.set_model, ag_provider, ag_model)
                if ag_thinking:
                    await asyncio.to_thread(session.client.set_thinking_level, ag_thinking)
            await asyncio.to_thread(
                session.submit_request,
                effective_prompt,
                "text",
                120.0,
                None,
                None,
                images or None,
            )
        except SessionBusyError as exc:
            loop.call_soon_threadsafe(
                queue.put_nowait, {"type": "error", "error": str(exc)}
            )
        except Exception as exc:
            loop.call_soon_threadsafe(
                queue.put_nowait, {"type": "error", "error": str(exc)}
            )
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    task = asyncio.create_task(_run_in_thread())

    async def event_generator():
        try:
            while True:
                if await request.is_disconnected():
                    if session.is_executing():
                        await asyncio.to_thread(session.abort_request)
                    break
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=0.5)
                except asyncio.TimeoutError:
                    continue
                if item is None:
                    break
                yield f"data: {json.dumps(item)}\n\n"
        except asyncio.CancelledError:
            if session.is_executing():
                await asyncio.to_thread(session.abort_request)
            raise
        finally:
            unsubscribe()
            if not task.done():
                task.cancel()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/abort")
async def abort_agent(
    body: AgentAbortRequest,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Cancel the active execution on a Pi session."""
    session = coordinator.get_session(body.sessionId)
    if session is None:
        try:
            session = coordinator.resume_session(body.sessionId)
        except KeyError:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Session '{body.sessionId}' not found",
            )
    coordinator.store.upsert(body.sessionId)
    if not session.is_executing():
        return {"status": "idle", "sessionId": body.sessionId}
    try:
        result = await asyncio.to_thread(session.abort_request)
    except PiRpcError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    return {"status": "aborted", "sessionId": body.sessionId, "result": result}


@router.post("/approve")
async def approve_agent_action(
    body: AgentApproveRequest,
    coordinator: Coordinator = Depends(get_coordinator),
) -> dict:
    """Approve or reject a pending tool execution for a session."""
    session = coordinator.get_session(body.sessionId)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session '{body.sessionId}' not found",
        )
    try:
        return session.resolve_approval(body.approvalId, body.approved)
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
