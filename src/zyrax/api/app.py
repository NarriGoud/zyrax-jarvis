"""ZYRAX FastAPI gateway application.

Thin communication gateway between the React frontend and Pi Agent Runtime
via ZYRAX Core's Coordinator, Session, and PiRpcClient.
"""

from __future__ import annotations

import logging
import os
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from loguru import logger

from zyrax.core.coordinator import Coordinator
from zyrax.browser.monitor import BrowserMonitor
from zyrax.config.settings import AppSettingsStore
from zyrax.observability import get_observability_worker
from zyrax.api.routers import agent, attachments, browser, health, memory, pi_settings, sessions, settings, system


class _UvicornAccessErrorFilter(logging.Filter):
    """Keep failed HTTP requests in the terminal as errors; drop successful polls."""

    _status_pattern = re.compile(r'HTTP/\S+"\s+(\d{3})(?:\s|$)')

    def filter(self, record: logging.LogRecord) -> bool:
        if record.levelno >= logging.ERROR:
            return True
        match = self._status_pattern.search(record.getMessage())
        if not match or int(match.group(1)) < 400:
            return False
        record.levelno = logging.ERROR
        record.levelname = logging.getLevelName(logging.ERROR)
        return True


def _configure_access_filter() -> None:
    uvicorn_access = logging.getLogger("uvicorn.access")
    for flt in tuple(uvicorn_access.filters):
        if isinstance(flt, _UvicornAccessErrorFilter):
            uvicorn_access.removeFilter(flt)
    uvicorn_access.addFilter(_UvicornAccessErrorFilter())


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize Coordinator and ObservabilityWorker on startup; shut down cleanly."""
    _configure_access_filter()
    worker = get_observability_worker()
    await worker.start()

    settings_store = AppSettingsStore()
    settings_store.load()
    app.state.settings_store = settings_store

    provider = os.environ.get("ZYRAX_PI_PROVIDER") or None
    model = os.environ.get("ZYRAX_PI_MODEL") or None
    coordinator = Coordinator(provider=provider, model=model)
    app.state.coordinator = coordinator
    browser_monitor = BrowserMonitor(port=int(os.environ.get("ZYRAX_CDP_PORT", "9222")))
    app.state.browser_monitor = browser_monitor
    logger.info("ZYRAX FastAPI gateway started")

    try:
        yield
    finally:
        logger.info("ZYRAX FastAPI gateway shutting down")
        browser_monitor.stop_browser()
        coordinator.shutdown()
        try:
            await worker.stop()
        except RuntimeError:
            pass


def create_app() -> FastAPI:
    """Create and configure the ZYRAX FastAPI application."""
    application = FastAPI(
        title="ZYRAX Gateway",
        description="Thin FastAPI gateway for Pi Agent Runtime",
        version="0.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health.router)
    application.include_router(sessions.router)
    application.include_router(agent.router)
    application.include_router(system.router)
    application.include_router(settings.router)
    application.include_router(pi_settings.router)
    application.include_router(memory.router)
    application.include_router(browser.router)
    application.include_router(attachments.router)

    dist_dir = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "frontend", "dist")
    )
    if os.path.isdir(dist_dir):
        application.mount("/", StaticFiles(directory=dist_dir, html=True), name="frontend")

    return application


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "zyrax.api.app:app",
        host=os.environ.get("ZYRAX_HOST", "127.0.0.1"),
        port=int(os.environ.get("ZYRAX_PORT", "8787")),
        reload=False,
    )
