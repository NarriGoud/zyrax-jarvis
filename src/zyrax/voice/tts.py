"""Piper TTS service adapter for the ZYRAX voice gateway.

Loads the Piper voice model from ZYRAX-owned assets (not the old Jarvis
installation) and synthesizes text to PCM audio for playback through
Pipecat's TTS pipeline.
"""

import asyncio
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
        try:
            pcm_bytes, sample_rate = await asyncio.to_thread(self._synthesize_pcm, text)
            if pcm_bytes:
                self._latency.on_tts_first_frame()
                yield TTSAudioRawFrame(
                    audio=pcm_bytes,
                    sample_rate=sample_rate,
                    num_channels=1,
                    context_id=context_id,
                )
        except Exception as e:
            print(f"[{_ts()}] PIPER TTS ERROR: {e}", flush=True)
            yield ErrorFrame(error=f"Piper TTS error: {e}")
        finally:
            yield TTSStoppedFrame(context_id=context_id)
