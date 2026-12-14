"""ZYRAX voice gateway entry point.

Runs the Pipecat voice pipeline with the Pi Coding Agent (via ZYRAX Core RPC)
as the agent runtime:

    Microphone -> Whisper STT -> ZYRAX Core -> Pi RPC -> streamed response ->
    Piper TTS -> Speaker

The Pipecat audio pipeline itself is unchanged; only the boundary between STT
and TTS now forwards to Pi instead of echoing.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

from loguru import logger

from zyrax.core import Coordinator
from zyrax.voice.latency import LatencyTracker
from zyrax.voice.pipeline import build_pipeline, build_runner, build_worker, shutdown_pipeline
from zyrax.voice.whisper_server import ensure_whisper_server, stop_whisper_server
from zyrax.observability import (
    get_observability_worker,
    emit_event,
    EV_GATEWAY_STARTED,
    EV_GATEWAY_SHUTDOWN,
)


def _default_provider() -> str:
    return os.environ.get("ZYRAX_PI_PROVIDER", "google")


def _default_model() -> str:
    return os.environ.get("ZYRAX_PI_MODEL", "gemini-2.5-flash")


async def main(no_pi: bool = False):
    logger.remove()
    logger.add(sys.stderr, level="INFO")

    print("=" * 60)
    if no_pi:
        print("   ZYRAX VOICE GATEWAY - PIPECAT (NO-PI ECHO MODE)")
    else:
        print("   ZYRAX VOICE GATEWAY - PIPECAT + PI CODING AGENT")
    print("=" * 60)

    ensure_whisper_server()

    provider = _default_provider()
    model = _default_model()
    logger.info(
        "gateway_starting",
        data={"event_type": "gateway_starting", "provider": provider, "model": model, "no_pi": no_pi},
    )

    # ZYRAX Core: one persistent Pi session for the local voice gateway (skipped in --no-pi mode).
    coordinator = None
    session = None
    if not no_pi:
        coordinator = Coordinator(provider=provider, model=model)
        session = coordinator.create_session("voice-gateway", start_timeout=20.0)

    # Pipeline components, initialized before try so finally can shut them down
    # even if an early exception prevents build_pipeline from completing.
    pipeline = None
    transport = None
    piper_tts = None
    whisper_stt = None

    # Start the Observability Worker (independent of the Logging Worker).
    # Started inside the try block so a failure during initialization does
    # not leave the worker running without a shutdown path.
    observability_worker = get_observability_worker()

    try:
        await observability_worker.start()
        await emit_event(
            EV_GATEWAY_STARTED,
            component="zyrax.voice.gateway",
            message="voice gateway started",
            data={"provider": provider, "model": model},
        )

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
        await emit_event(
            EV_GATEWAY_SHUTDOWN,
            component="zyrax.voice.gateway",
            message="voice gateway shut down",
        )
        if session is not None:
            try:
                session.close(timeout=10.0)
            except Exception as exc:  # pragma: no cover - best effort cleanup
                logger.warning("session_close_failed", data={"event_type": "session_close_failed", "error": str(exc)})
        if coordinator is not None:
            try:
                coordinator.shutdown(timeout=10.0)
            except Exception as exc:  # pragma: no cover - best effort cleanup
                logger.warning("coordinator_shutdown_failed", data={"event_type": "coordinator_shutdown_failed", "error": str(exc)})
        stop_whisper_server()
        if pipeline is not None:
            shutdown_pipeline(pipeline, transport, piper_tts, whisper_stt)
        await observability_worker.stop(timeout=5.0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="ZYRAX Voice Gateway")
    parser.add_argument(
        "--no-pi",
        action="store_true",
        help="Run mic -> Whisper STT -> Piper TTS without starting Pi.",
    )
    args = parser.parse_args()
    try:
        asyncio.run(main(no_pi=args.no_pi))
    except KeyboardInterrupt:
        print("\nZYRAX voice gateway stopped.")
    finally:
        stop_whisper_server()
