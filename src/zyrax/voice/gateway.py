"""ZYRAX voice gateway entry point.

Runs the Pipecat voice pipeline with the Pi Coding Agent (via ZYRAX Core RPC)
as the agent runtime:

    Microphone -> Whisper STT -> ZYRAX Core -> Pi RPC -> streamed response ->
    Piper TTS -> Speaker

The Pipecat audio pipeline itself is unchanged; only the boundary between STT
and TTS now forwards to Pi instead of echoing.
"""

from __future__ import annotations

import asyncio
import os
import sys

from loguru import logger

from zyrax.core import Coordinator
from zyrax.voice.latency import LatencyTracker
from zyrax.voice.pipeline import build_pipeline, build_runner, build_worker
from zyrax.voice.whisper_server import ensure_whisper_server, stop_whisper_server


def _default_provider() -> str:
    return os.environ.get("ZYRAX_PI_PROVIDER", "google")


def _default_model() -> str:
    return os.environ.get("ZYRAX_PI_MODEL", "gemini-2.5-flash")


async def main():
    logger.remove()
    logger.add(sys.stderr, level="INFO")

    print("=" * 60)
    print("   ZYRAX VOICE GATEWAY - PIPECAT + PI CODING AGENT")
    print("=" * 60)

    ensure_whisper_server()

    provider = _default_provider()
    model = _default_model()
    logger.info(
        "gateway_starting",
        data={"event_type": "gateway_starting", "provider": provider, "model": model},
    )

    # ZYRAX Core: one persistent Pi session for the local voice gateway.
    coordinator = Coordinator(provider=provider, model=model)
    session = coordinator.create_session("voice-gateway", start_timeout=20.0)

    try:
        latency = LatencyTracker()
        pipeline, transport, piper_tts, whisper_stt = build_pipeline(
            latency, session=session
        )

        worker = build_worker(pipeline)
        runner = build_runner()

        await runner.add_workers(worker)

        print("\nVoice gateway ready. Speak into microphone (Ctrl+C to stop).\n", flush=True)
        await runner.run()
    finally:
        logger.info("gateway_shutting_down", data={"event_type": "gateway_shutting_down"})
        try:
            session.close(timeout=10.0)
        except Exception as exc:  # pragma: no cover - best effort cleanup
            logger.warning("session_close_failed", data={"event_type": "session_close_failed", "error": str(exc)})
        try:
            coordinator.shutdown(timeout=10.0)
        except Exception as exc:  # pragma: no cover - best effort cleanup
            logger.warning("coordinator_shutdown_failed", data={"event_type": "coordinator_shutdown_failed", "error": str(exc)})
        stop_whisper_server()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZYRAX voice gateway stopped.")
    finally:
        stop_whisper_server()
