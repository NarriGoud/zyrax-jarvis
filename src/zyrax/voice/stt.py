"""Whisper STT service adapter for the ZYRAX voice gateway.

Adapts the local Whisper HTTP server to Pipecat's SegmentedSTTService
interface. Audio is captured at 16 kHz, mono, 16-bit PCM and posted to
the Whisper server /inference endpoint.
"""

import asyncio
import io
import time
import wave
from collections.abc import AsyncGenerator
from datetime import datetime

from pipecat.frames.frames import ErrorFrame, TranscriptionFrame
from pipecat.services.settings import STTSettings
from pipecat.services.stt_service import SegmentedSTTService
from pipecat.utils.time import time_now_iso8601

from .whisper_server import whisper_inference_url
from zyrax.observability import (
    emit_event,
    EV_STT_PROCESSING_STARTED,
    EV_STT_PROCESSING_COMPLETED,
    EV_STT_PROCESSING_FAILED,
    CATEGORY_VOICE,
)

_NON_SPEECH_MARKERS = {
    "[BLANK_AUDIO]", "[SILENCE]", "[NOISE]", "[MUSIC]",
    "(SILENCE)", "(BLANK_AUDIO)", "(NOISE)",
}


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


class WhisperSTTService(SegmentedSTTService):
    """Pipecat SegmentedSTTService adapter for the local Whisper HTTP server."""

    def __init__(self, latency, sample_rate: int = 16000):
        super().__init__(
            sample_rate=sample_rate,
            settings=STTSettings(
                model="ggml-tiny.en.bin",
                language="en",
            ),
        )
        self._latency = latency

    def _build_wav_bytes(self, pcm_bytes: bytes) -> io.BytesIO:
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # 16-bit PCM
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm_bytes)
        buf.seek(0)
        return buf

    def _post_to_whisper(self, pcm_bytes: bytes) -> str:
        import requests

        wav_buf = self._build_wav_bytes(pcm_bytes)
        response = requests.post(
            whisper_inference_url(),
            files={"file": ("audio.wav", wav_buf, "audio/wav")},
            timeout=30,
        )
        response.raise_for_status()
        return response.json().get("text", "").strip()

    async def run_stt(self, audio: bytes) -> AsyncGenerator:
        if not audio:
            return
        t_start = time.perf_counter()
        await emit_event(
            EV_STT_PROCESSING_STARTED,
            component="zyrax.voice.stt",
            message="STT processing started",
            category=CATEGORY_VOICE,
            data={"audio_bytes": len(audio)},
        )
        try:
            text = await asyncio.to_thread(self._post_to_whisper, audio)
            if not text or text.upper() in _NON_SPEECH_MARKERS:
                print(f"[{_ts()}] WHISPER: (empty / non-speech)", flush=True)
                return
            print(f"\n[{_ts()}] WHISPER TRANSCRIPTION: {text}", flush=True)
            self._latency.on_stt_done()
            duration_ms = (time.perf_counter() - t_start) * 1000
            await emit_event(
                EV_STT_PROCESSING_COMPLETED,
                component="zyrax.voice.stt",
                message="STT transcription completed",
                category=CATEGORY_VOICE,
                data={
                    "text_length": len(text),
                    "audio_bytes": len(audio),
                    "duration_ms": round(duration_ms, 2),
                },
            )
            yield TranscriptionFrame(
                text=text,
                user_id="user",
                timestamp=time_now_iso8601(),
            )
        except Exception as e:  # noqa: BLE001
            print(f"[{_ts()}] WHISPER REQUEST FAILED: {e}", flush=True)
            duration_ms = (time.perf_counter() - t_start) * 1000
            await emit_event(
                EV_STT_PROCESSING_FAILED,
                component="zyrax.voice.stt",
                message="STT processing failed",
                category=CATEGORY_VOICE,
                data={
                    "error": str(e),
                    "audio_bytes": len(audio),
                    "duration_ms": round(duration_ms, 2),
                },
            )
            yield ErrorFrame(error=f"Whisper STT error: {e}")
