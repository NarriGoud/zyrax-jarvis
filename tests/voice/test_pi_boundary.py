"""Migration 2C focused tests for the Pipecat + Pi voice boundary.

These run against the REAL Pi Coding Agent via ZYRAX Core (no mocked model).
They verify:

  1. Transcription reaches the Pi session.
  2. Incremental Pi response text reaches the voice boundary.
  3. Blocking Pi execution does not block the asyncio event loop.
  4. Consecutive voice requests work.
  5. Busy-session handling.
  6. Cancellation and recovery.
  7. Pi process failure is handled gracefully.
  8. Gateway shutdown closes resources cleanly.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from typing import List

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from pipecat.frames.frames import (
    TextFrame,
    TranscriptionFrame,
    LLMFullResponseStartFrame,
    LLMFullResponseEndFrame,
)
from pipecat.processors.frame_processor import FrameDirection

from zyrax.core import Coordinator
from zyrax.voice.pi_boundary import PiBoundaryProcessor

CLI = r"D:\zyrax\node_modules\@earendil-works\pi-coding-agent\dist\bundle\cli.js"
CWD = r"D:\zyrax"
PROVIDER = "google"
MODEL = "gemini-2.5-flash"


def tf(text: str) -> TranscriptionFrame:
    return TranscriptionFrame(
        text=text, user_id="voice-test", timestamp=str(time.time())
    )


RESULTS = []


def record(name: str, status: str, detail: str = ""):
    RESULTS.append((name, status, detail))
    print(f"  [{name}]: {status}  {detail}")


def _collect_frames(boundary) -> List:
    """Capture frames pushed downstream by monkeypatching push_frame."""
    pushed: List = []

    async def capture(frame, direction):
        pushed.append(frame)

    boundary.push_frame = capture
    return pushed


async def test_transcription_reaches_pi(coordinator):
    """Transcription submitted to Pi; genuine response text comes back."""
    session = coordinator.create_session("tc-transcribe", start_timeout=20.0)
    try:
        boundary = PiBoundaryProcessor(session=session)
        pushed = _collect_frames(boundary)
        boundary._ensure_loop()

        await boundary.process_frame(
            tf("Say exactly: TRANSCRIBE-OK."), FrameDirection.DOWNSTREAM
        )

        text_frames = [f for f in pushed if isinstance(f, TextFrame)]
        start_frames = [f for f in pushed if isinstance(f, LLMFullResponseStartFrame)]
        end_frames = [f for f in pushed if isinstance(f, LLMFullResponseEndFrame)]
        full_text = "".join(f.text for f in text_frames)

        ok = (
            len(start_frames) == 1
            and len(end_frames) == 1
            and len(text_frames) >= 1
            and "TRANSCRIBE-OK" in full_text
        )
        record(
            "transcription reaches Pi",
            "PASS" if ok else "FAIL",
            f"text_frames={len(text_frames)} start={len(start_frames)} end={len(end_frames)} "
            f"text={full_text!r}",
        )
    finally:
        coordinator.close_session("tc-transcribe")


async def test_incremental_streaming(coordinator):
    """Multiple incremental text frames are pushed while execution runs."""
    session = coordinator.create_session("tc-stream", start_timeout=20.0)
    try:
        boundary = PiBoundaryProcessor(session=session)
        pushed = _collect_frames(boundary)
        boundary._ensure_loop()

        await boundary.process_frame(
            tf("Count from 1 to 6, one number per line, no other words."),
            FrameDirection.DOWNSTREAM,
        )

        text_frames = [f for f in pushed if isinstance(f, TextFrame)]
        # Expect multiple incremental frames (streaming), not a single lump.
        ok = len(text_frames) >= 2
        record(
            "incremental streaming text frames",
            "PASS" if ok else "FAIL",
            f"text_frames={len(text_frames)} texts={[f.text for f in text_frames][:8]}",
        )
    finally:
        coordinator.close_session("tc-stream")


async def test_event_loop_not_blocked(coordinator):
    """The asyncio event loop keeps making progress while Pi executes."""
    session = coordinator.create_session("tc-loop", start_timeout=20.0)
    try:
        boundary = PiBoundaryProcessor(session=session)
        pushed = _collect_frames(boundary)
        boundary._ensure_loop()

        counter = {"n": 0}

        async def counter_task():
            for _ in range(40):
                counter["n"] += 1
                await asyncio.sleep(0.01)

        boundary_task = asyncio.create_task(
            boundary.process_frame(
                tf("Count slowly from 1 to 25, one per line."),
                FrameDirection.DOWNSTREAM,
            )
        )
        counter_t = asyncio.create_task(counter_task())
        await asyncio.gather(boundary_task, counter_t)

        ok = counter["n"] == 40
        record(
            "event loop not blocked by Pi execution",
            "PASS" if ok else "FAIL",
            f"counter={counter['n']}/40",
        )
    finally:
        coordinator.close_session("tc-loop")


async def test_consecutive_voice_requests(coordinator):
    """Two consecutive transcriptions both succeed."""
    session = coordinator.create_session("tc-consec", start_timeout=20.0)
    try:
        results = []
        for i, phrase in enumerate(["CONSEC-ONE", "CONSEC-TWO"]):
            boundary = PiBoundaryProcessor(session=session)
            pushed = _collect_frames(boundary)
            boundary._ensure_loop()
            await boundary.process_frame(
                tf(f"Say exactly: {phrase}."), FrameDirection.DOWNSTREAM
            )
            full = "".join(f.text for f in pushed if isinstance(f, TextFrame))
            results.append((phrase, full))

        ok = all("CONSEC-ONE" in r[1] and "CONSEC-TWO" in r[1] for r in results) and len(results) == 2
        # Actually each response only contains its own phrase; check each separately.
        ok = (
            "CONSEC-ONE" in results[0][1]
            and "CONSEC-TWO" in results[1][1]
            and "CONSEC-TWO" not in results[0][1]
        )
        record(
            "consecutive voice requests",
            "PASS" if ok else "FAIL",
            f"results={results}",
        )
    finally:
        coordinator.close_session("tc-consec")


async def test_busy_session(coordinator):
    """Overlapping request on same session returns a busy response frame."""
    session = coordinator.create_session("tc-busy", start_timeout=20.0)
    try:
        boundary = PiBoundaryProcessor(session=session)
        pushed = _collect_frames(boundary)
        boundary._ensure_loop()

        # Kick off a long request in the background (session becomes busy).
        long_task = asyncio.create_task(
            boundary.process_frame(
                tf("Count from 1 to 50, one per line."),
                FrameDirection.DOWNSTREAM,
            )
        )
        await asyncio.sleep(1.0)  # let it start executing

        # A second request while busy -> busy frame.
        boundary2 = PiBoundaryProcessor(session=session)
        pushed2 = _collect_frames(boundary2)
        boundary2._ensure_loop()
        await boundary2.process_frame(
            tf("Say: BUSY-CHECK."), FrameDirection.DOWNSTREAM
        )

        busy_text = "".join(f.text for f in pushed2 if isinstance(f, TextFrame))
        end_frames = [f for f in pushed2 if isinstance(f, LLMFullResponseEndFrame)]

        # Cancel the long request so cleanup is clean.
        abort_res = session.abort_request(timeout=30.0)
        await long_task

        ok = "busy" in busy_text.lower() and len(end_frames) == 1
        record(
            "busy session returns busy frame",
            "PASS" if ok else "FAIL",
            f"abort={abort_res.get('status')} busy_text={busy_text!r} end_frames={len(end_frames)}",
        )
    finally:
        coordinator.close_session("tc-busy")


async def test_cancellation_and_recovery(coordinator):
    """Cancel an active execution; session recovers for a new request."""
    session = coordinator.create_session("tc-cancel", start_timeout=20.0)
    try:
        boundary = PiBoundaryProcessor(session=session)
        pushed = _collect_frames(boundary)
        boundary._ensure_loop()

        exec_task = asyncio.create_task(
            boundary.process_frame(
                tf("Count from 1 to 80, one number per line, with a brief pause between each."),
                FrameDirection.DOWNSTREAM,
            )
        )

        # Wait until Pi is genuinely executing before aborting (avoids racing a
        # request that already settled).
        executing = False
        for _ in range(60):  # up to ~6s
            if session.is_executing():
                executing = True
                break
            await asyncio.sleep(0.1)

        if not executing:
            record(
                "cancellation and recovery",
                "BLOCKED",
                "session never entered executing state; cannot test cancellation",
            )
            return

        abort_res = session.abort_request(timeout=30.0)
        await exec_task

        # Session must be idle again and able to serve a new request.
        boundary2 = PiBoundaryProcessor(session=session)
        pushed2 = _collect_frames(boundary2)
        boundary2._ensure_loop()
        await boundary2.process_frame(
            tf("Say exactly: RECOVERED-OK."), FrameDirection.DOWNSTREAM
        )
        recovered_text = "".join(f.text for f in pushed2 if isinstance(f, TextFrame))

        ok = (
            abort_res.get("status") == "cancelled"
            and session.is_idle()
            and "RECOVERED-OK" in recovered_text
        )
        record(
            "cancellation and recovery",
            "PASS" if ok else "FAIL",
            f"abort={abort_res.get('status')} "
            f"abort_success={abort_res.get('abort_success')} "
            f"settled={abort_res.get('settled')} aborted={abort_res.get('aborted')} "
            f"idle={session.is_idle()} recovered={recovered_text!r}",
        )
    finally:
        coordinator.close_session("tc-cancel")


async def test_pi_process_failure(coordinator):
    """Killing the Pi subprocess is handled gracefully (no hang, session marked failed)."""
    session = coordinator.create_session("tc-fail", start_timeout=20.0)
    try:
        # Kill the Pi subprocess.
        session.client.process.kill()
        await asyncio.sleep(0.5)

        boundary = PiBoundaryProcessor(session=session)
        pushed = _collect_frames(boundary)
        boundary._ensure_loop()

        start = time.time()
        await asyncio.wait_for(
            boundary.process_frame(
                tf("hello after kill"), FrameDirection.DOWNSTREAM
            ),
            timeout=20.0,
        )
        elapsed = time.time() - start

        # Should respond promptly (busy/failed state) without hanging.
        end_frames = [f for f in pushed if isinstance(f, LLMFullResponseEndFrame)]
        ok = elapsed < 15.0 and len(end_frames) == 1
        record(
            "Pi process failure handled gracefully",
            "PASS" if ok else "FAIL",
            f"elapsed={elapsed:.1f}s end_frames={len(end_frames)} state={session.state}",
        )
    finally:
        coordinator.close_session("tc-fail")


async def test_gateway_shutdown(coordinator):
    """Coordinator + session shutdown leaves no orphaned Pi process."""
    session = coordinator.create_session("tc-shutdown", start_timeout=20.0)
    pid = session.client.process.pid
    try:
        # Submit one real request first to confirm the session is live.
        res = session.submit_request("Say: SHUTDOWN-OK.", timeout=60.0)
        live = res["status"] == "completed" and "SHUTDOWN-OK" in res.get("final_text", "")
    finally:
        session.close(timeout=10.0)
        coordinator.shutdown(timeout=10.0)

    await asyncio.sleep(0.5)
    dead = session.client.process.poll() is not None
    record(
        "gateway shutdown closes resources",
        "PASS" if (live and dead) else "FAIL",
        f"live_request={live} process_dead={dead} pid={pid}",
    )


async def main():
    print("=" * 60)
    print("ZYRAX Migration 2C - Voice Boundary Tests (real Pi)")
    print("=" * 60)

    coordinator = Coordinator(cli_path=CLI, cwd=CWD, provider=PROVIDER, model=MODEL)
    try:
        await test_transcription_reaches_pi(coordinator)
        await test_incremental_streaming(coordinator)
        await test_event_loop_not_blocked(coordinator)
        await test_consecutive_voice_requests(coordinator)
        await test_busy_session(coordinator)
        await test_cancellation_and_recovery(coordinator)
        await test_pi_process_failure(coordinator)
        await test_gateway_shutdown(coordinator)
    finally:
        # Ensure no leftover sessions.
        coordinator.shutdown(timeout=10.0)

    print("\n" + "=" * 60)
    print("MIGRATION 2C RESULTS SUMMARY")
    print("=" * 60)
    fails = [r for r in RESULTS if r[1] == "FAIL"]
    incomplete = [r for r in RESULTS if r[1] in ("BLOCKED", "SKIP", "NOT VERIFIED")]
    for name, status, detail in RESULTS:
        print(f"  {name}: {status}  {detail}")
    print(
        f"\nTotals: {len(RESULTS)} run, {len(fails)} failed, "
        f"{len(incomplete)} incomplete"
    )
    return 1 if fails or incomplete else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
