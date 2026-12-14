"""Browser lifecycle and CDP screencast WebSocket router."""

from __future__ import annotations

import asyncio
from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect, status

from zyrax.browser.monitor import BrowserMonitor

router = APIRouter(tags=["browser"])


def get_browser_monitor(request: Request) -> BrowserMonitor:
    return request.app.state.browser_monitor


@router.get("/browser/status")
def browser_status(monitor: BrowserMonitor = Depends(get_browser_monitor)) -> dict:
    """Return current BrowserMonitor and Chromium status."""
    return {
        "running": monitor.is_running,
        "cdp_endpoint": monitor.cdp_endpoint,
        "port": monitor.port,
        "url": monitor.get_current_url(),
    }


@router.post("/browser/start")
async def browser_start(monitor: BrowserMonitor = Depends(get_browser_monitor)) -> dict:
    """Start isolated Chromium with CDP enabled (no-op if already running)."""
    if monitor.is_running:
        return {
            "status": "already_running",
            "running": True,
            "cdp_endpoint": monitor.cdp_endpoint,
            "url": monitor.get_current_url(),
        }
    ok = await asyncio.to_thread(monitor.start_browser)
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to start Chromium or expose CDP endpoint",
        )
    return {
        "status": "started",
        "running": True,
        "cdp_endpoint": monitor.cdp_endpoint,
        "url": monitor.get_current_url(),
    }


@router.post("/browser/stop")
async def browser_stop(monitor: BrowserMonitor = Depends(get_browser_monitor)) -> dict:
    """Stop Chromium and close all CDP screencast connections."""
    await asyncio.to_thread(monitor.stop_browser)
    return {"status": "stopped", "running": False}


@router.websocket("/ws/browser")
async def browser_websocket(ws: WebSocket) -> None:
    """Stream binary JPEG viewport frames and JSON status/navigation events."""
    await ws.accept()
    monitor: BrowserMonitor = ws.app.state.browser_monitor
    last_frame: bytes | None = None
    last_url: str | None = None

    try:
        await ws.send_json({
            "type": "status",
            "running": monitor.is_running,
            "url": monitor.get_current_url(),
        })
        last_url = monitor.get_current_url()

        while True:
            frame = monitor.get_latest_frame()
            if frame is not None and frame is not last_frame:
                await ws.send_bytes(frame)
                last_frame = frame

            url = monitor.get_current_url()
            if url and url != last_url:
                await ws.send_json({"type": "navigation", "url": url})
                last_url = url

            await asyncio.sleep(0.05)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
