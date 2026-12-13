"""ZYRAX application preferences router (/settings/app)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ValidationError

from zyrax.config.settings import AppSettings, AppSettingsStore

router = APIRouter(prefix="/settings/app", tags=["settings"])


def get_settings_store(request: Request) -> AppSettingsStore:
    return request.app.state.settings_store


class AppSettingsPatch(BaseModel):
    general: Optional[Dict[str, Any]] = None
    voice_audio: Optional[Dict[str, Any]] = None


@router.get("")
def get_app_settings(store: AppSettingsStore = Depends(get_settings_store)) -> dict:
    """Retrieve General and Voice & Audio preferences."""
    return store.get().model_dump()


@router.patch("")
def patch_app_settings(
    body: AppSettingsPatch,
    store: AppSettingsStore = Depends(get_settings_store),
) -> dict:
    """Partially update General and/or Voice & Audio preferences."""
    patch_dict = body.model_dump(exclude_none=True)
    try:
        updated = store.patch(patch_dict)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(),
        ) from exc
    return updated.model_dump()


@router.put("")
def put_app_settings(
    body: AppSettings,
    store: AppSettingsStore = Depends(get_settings_store),
) -> dict:
    """Replace the complete application preference configuration."""
    updated = store.replace(body)
    return updated.model_dump()
