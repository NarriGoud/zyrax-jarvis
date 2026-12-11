"""Piper TTS service adapter for the ZYRAX voice gateway.

Loads the Piper voice model from ZYRAX-owned assets (not the old Jarvis
installation) and synthesizes text to PCM audio for playback through
Pipecat's TTS pipeline.
"""

import asyncio
import time
from collections.abc import AsyncGenerator
from datetime import datetime

import os

from pipecat.frames.frames import (
    ErrorFrame,
    LLMFullResponseEndFrame,
    TextFrame,
    TTSAudioRawFrame,
    TTSStartedFrame,
    TTSStoppedFrame,
)
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService
from piper import PiperVoice

from .whisper_server import _PROJECT_ROOT
from zyrax.observability import (
    emit_event,
    EV_TTS_PROCESSING_STARTED,
    EV_TTS_PROCESSING_COMPLETED,
    EV_TTS_PROCESSING_FAILED,
    EV_TTS_FIRST_AUDIO_FRAME,
    CATEGORY_VOICE,
)

_PIPER_DIR = os.path.join(_PROJECT_ROOT, "assets", "piper")
_PIPER_VOICE_PATH = os.path.join(_PIPER_DIR, "voices", "en_US-ryan-medium.onnx")


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


class PiperTTSService(TTSService):
    """Pipecat TTSService adapter using the local Piper voice model."""

    def __init__(self, latency):
        self._voice = PiperVoice.load(_PIPER_VOICE_PATH)
        sample_rate = self._voice.config.sample_rate
        super().__init__(
            sample_rate=sample_rate,
            settings=TTSSettings(
                model="en_US-ryan-medium.onnx",
                voice="en_US-ryan-medium",
                language="en",
            ),
        )
        self._latency = latency

    def _synthesize_pcm(self, text: str):
        samplerate = self.sample_rate
        chunks = []
        for audio_chunk in self._voice.synthesize(text):
            samplerate = audio_chunk.sample_rate
            chunks.append(audio_chunk.audio_int16_array.tobytes())
        return b"".join(chunks), samplerate

    async def process_frame(self, frame, direction):
        if isinstance(frame, TextFrame) and frame.text:
            self._latency.on_llm_token()
        elif isinstance(frame, LLMFullResponseEndFrame):
            self._latency.on_llm_end()
        await super().process_frame(frame, direction)

    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator:
        if not text.strip():
            return
        print(f"[{_ts()}] PIPER TTS: {text.strip()}", flush=True)
        yield TTSStartedFrame(context_id=context_id)
        t_start = time.perf_counter()
        await emit_event(
            EV_TTS_PROCESSING_STARTED,
            component="zyrax.voice.tts",
            message="TTS processing started",
            category=CATEGORY_VOICE,
            data={"context_id": context_id, "text_length": len(text)},
        )
        try:
            pcm_bytes, sample_rate = await asyncio.to_thread(self._synthesize_pcm, text)
            if pcm_bytes:
                self._latency.on_tts_first_frame()
                duration_ms = (time.perf_counter() - t_start) * 1000
                await emit_event(
                    EV_TTS_FIRST_AUDIO_FRAME,
                    component="zyrax.voice.tts",
                    message="TTS first audio frame",
                    category=CATEGORY_VOICE,
                    data={
                        "context_id": context_id,
                        "audio_bytes": len(pcm_bytes),
                        "duration_ms": round(duration_ms, 2),
                    },
                )
                yield TTSAudioRawFrame(
                    audio=pcm_bytes,
                    sample_rate=sample_rate,
                    num_channels=1,
                    context_id=context_id,
                )
                duration_ms = (time.perf_counter() - t_start) * 1000
                await emit_event(
                    EV_TTS_PROCESSING_COMPLETED,
                    component="zyrax.voice.tts",
                    message="TTS processing completed",
                    category=CATEGORY_VOICE,
                    data={
                        "context_id": context_id,
                        "duration_ms": round(duration_ms, 2),
                    },
                )
        except Exception as e:
            print(f"[{_ts()}] PIPER TTS ERROR: {e}", flush=True)
            duration_ms = (time.perf_counter() - t_start) * 1000
            await emit_event(
                EV_TTS_PROCESSING_FAILED,
                component="zyrax.voice.tts",
                message="TTS processing failed",
                category=CATEGORY_VOICE,
                data={
                    "error": str(e),
                    "context_id": context_id,
                    "duration_ms": round(duration_ms, 2),
                },
            )
            yield ErrorFrame(error=f"Piper TTS error: {e}")
        finally:
            yield TTSStoppedFrame(context_id=context_id)
