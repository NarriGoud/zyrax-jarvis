"""FastAPI dependency providers for ZYRAX."""

from __future__ import annotations

from fastapi import Request

from zyrax.core.coordinator import Coordinator


def get_coordinator(request: Request) -> Coordinator:
    """Return the active Coordinator instance from FastAPI app state."""
    return request.app.state.coordinator
