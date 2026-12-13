"""Persistent ZYRAX application preferences (General & Voice/Audio).

Stores only ZYRAX UI/application preferences in a local JSON file with
atomic writes. Pi Agent Runtime configuration is never duplicated here.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from typing import Any, Dict, Literal, Optional

from loguru import logger
from pydantic import BaseModel, Field

_HERE = os.path.abspath(__file__)
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(_HERE))))
_DEFAULT_SETTINGS_PATH = os.path.join(_PROJECT_ROOT, "data", "settings.json")


class GeneralSettings(BaseModel):
    theme: Literal["system", "light", "dark"] = "dark"
    response_width: Literal["standard", "wide"] = "standard"
    send_with_enter: bool = True
    show_thinking: bool = False
    show_cost_per_message: bool = True


class VoiceAudioSettings(BaseModel):
    input_device: Optional[str] = None
    output_device: Optional[str] = None
    stt_provider: str = "whisper"
    stt_model: str = "ggml-tiny.en"
    tts_provider: str = "piper"
    tts_model: str = "en_US-lessac-medium"
    tts_voice: str = "en_US-lessac-medium"
    speech_speed: float = Field(default=1.0, ge=0.5, le=2.0)
    auto_speak: bool = True
    voice_activation: bool = False


class AppSettings(BaseModel):
    general: GeneralSettings = Field(default_factory=GeneralSettings)
    voice_audio: VoiceAudioSettings = Field(default_factory=VoiceAudioSettings)


class AppSettingsStore:
    """Thread-safe in-memory + atomic JSON store for ZYRAX app preferences."""

    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or _DEFAULT_SETTINGS_PATH
        self._lock = threading.Lock()
        self._settings = AppSettings()

    def load(self) -> AppSettings:
        """Load settings from JSON, applying defaults for missing/invalid data."""
        with self._lock:
            if not os.path.exists(self.path):
                self._settings = AppSettings()
                self._write_atomic(self._settings)
                return self._settings
            try:
                with open(self.path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if not isinstance(raw, dict):
                    raise ValueError("settings.json root must be a JSON object")
                self._settings = AppSettings.model_validate(raw)
            except Exception as exc:
                logger.warning(f"Invalid settings.json ({exc}); using defaults")
                self._settings = AppSettings()
            return self._settings

    def get(self) -> AppSettings:
        with self._lock:
            return self._settings.model_copy(deep=True)

    def replace(self, new_settings: AppSettings) -> AppSettings:
        with self._lock:
            self._settings = new_settings.model_copy(deep=True)
            self._write_atomic(self._settings)
            return self._settings.model_copy(deep=True)

    def patch(self, patch_data: Dict[str, Any]) -> AppSettings:
        with self._lock:
            current = self._settings.model_dump()
            for section in ("general", "voice_audio"):
                if section in patch_data and isinstance(patch_data[section], dict):
                    current[section].update(patch_data[section])
            validated = AppSettings.model_validate(current)
            self._settings = validated
            self._write_atomic(self._settings)
            return self._settings.model_copy(deep=True)

    def _write_atomic(self, settings: AppSettings) -> None:
        parent = os.path.dirname(self.path)
        os.makedirs(parent, exist_ok=True)
        payload = json.dumps(settings.model_dump(), indent=2) + "\n"
        fd, tmp_path = tempfile.mkstemp(dir=parent, prefix=".settings_", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            os.replace(tmp_path, self.path)
        except Exception:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            raise
