"""ZYRAX voice gateway entry point.

Runs the Pipecat voice pipeline standalone for testing and validation.
No Pi integration, no Qwen, no legacy Jarvis application code.
"""

import asyncio
import sys

from loguru import logger

from zyrax.voice.latency import LatencyTracker
from zyrax.voice.pipeline import build_pipeline, build_runner, build_worker
from zyrax.voice.whisper_server import ensure_whisper_server, stop_whisper_server


async def main():
    logger.remove()
    logger.add(sys.stderr, level="INFO")

    print("=" * 60)
    print("   ZYRAX VOICE GATEWAY - PIPECAT PIPELINE")
    print("=" * 60)

    ensure_whisper_server()

    latency = LatencyTracker()
    pipeline, transport, piper_tts, whisper_stt = build_pipeline(latency)

    worker = build_worker(pipeline)
    runner = build_runner()

    await runner.add_workers(worker)

    print("\nVoice gateway ready. Speak into microphone (Ctrl+C to stop).\n", flush=True)
    await runner.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nZYRAX voice gateway stopped.")
    finally:
        stop_whisper_server()
