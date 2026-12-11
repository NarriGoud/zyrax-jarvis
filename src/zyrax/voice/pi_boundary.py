"""Voice boundary: connects Whisper transcription to Pi Coding Agent via ZYRAX Core.

Normal transcriptions are executed in background tasks so this processor can
continue receiving frames while Pi is working. Explicit stop commands bypass
normal prompt submission and invoke the session's native Pi cancellation path.
"""

from __future__ import annotations

import asyncio
import re
import threading
from concurrent.futures import Future
from typing import List, Optional

from pipecat.frames.frames import (
    Frame,
    TextFrame,
    TranscriptionFrame,
    LLMFullResponseStartFrame,
    LLMFullResponseEndFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from zyrax.core.session import Session
from zyrax.utils.logger import get_logger
from zyrax.observability import (
    emit_event,
    EV_VOICE_FRAME_RECEIVED,
    EV_VOICE_RESPONSE_EMITTED,
    EV_VOICE_CANCELLATION_REQUESTED,
    EV_VOICE_CANCELLATION_RESULT,
    CATEGORY_VOICE,
)

_logger = get_logger(component="zyrax.voice.pi_boundary")


# Deliberately use explicit whole-command matches. A normal request that merely
# mentions the word "stop" must not accidentally abort the active execution.
_STOP_COMMANDS = {
    "stop",
    "stop now",
    "stop the task",
    "stop current task",
    "stop the current task",
    "stop running task",
    "stop the running task",
    "cancel",
    "cancel task",
    "cancel the task",
    "cancel current task",
    "cancel the current task",
    "cancel execution",
    "cancel the current execution",
    "abort",
    "abort task",
    "abort the task",
    "abort current task",
    "abort the current task",
    "terminate task",
    "terminate the current task",
}


def _normalize_command(text: str) -> str:
    text = text.casefold().replace("'", "")
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())


def _is_stop_command(text: str) -> bool:
    return _normalize_command(text) in _STOP_COMMANDS


class PiBoundaryProcessor(FrameProcessor):
    """Forwards transcriptions to Pi and handles stop commands concurrently."""

    def __init__(self, session: Optional[Session] = None):
        super().__init__()
        self._session = session
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._active_request_task: Optional[asyncio.Task] = None
        self._cancel_task: Optional[asyncio.Task] = None

    def _ensure_loop(self) -> asyncio.AbstractEventLoop:
        if self._loop is None:
            self._loop = asyncio.get_running_loop()
        return self._loop

    async def _push_text(self, text: str) -> None:
        await self.push_frame(TextFrame(text=text), FrameDirection.DOWNSTREAM)

    async def _emit_notice(self, text: str, direction: FrameDirection) -> None:
        await self.push_frame(LLMFullResponseStartFrame(), direction)
        await self.push_frame(TextFrame(text=text), direction)
        await self.push_frame(LLMFullResponseEndFrame(), direction)

    async def _handle_stop(self, direction: FrameDirection) -> None:
        """Run native Pi cancellation without waiting for the active request task."""
        if self._session is None:
            await self._emit_notice("[ZYRAX: Pi session is not available]", direction)
            return

        if self._cancel_task is not None and not self._cancel_task.done():
            _logger.info("cancellation_already_in_progress", data={"event_type": "cancellation_already_in_progress"})
            return

        if not self._session.is_executing():
            await self._emit_notice("[ZYRAX: no active task to stop]", direction)
            return

        _logger.info("voice_stop_command_received", data={"event_type": "voice_stop_command_received"})
        await emit_event(
            EV_VOICE_CANCELLATION_REQUESTED,
            component="zyrax.voice.pi_boundary",
            session_id=self._session.session_id if self._session else None,
            message="voice cancellation requested",
            category=CATEGORY_VOICE,
        )
        loop = self._ensure_loop()

        async def cancel_active_request() -> None:
            try:
                result = await loop.run_in_executor(None, self._session.abort_request)
                _logger.info(
                    "voice_cancellation_result",
                    data={
                        "event_type": "voice_cancellation_result",
                        "status": result.get("status"),
                        "abort_success": result.get("abort_success"),
                        "aborted": result.get("aborted"),
                        "settled": result.get("settled"),
                        "conversation_reset": result.get("conversation_reset"),
                        "error": result.get("error"),
                    },
                )
                await emit_event(
                    EV_VOICE_CANCELLATION_RESULT,
                    component="zyrax.voice.pi_boundary",
                    session_id=self._session.session_id if self._session else None,
                    message="voice cancellation result",
                    category=CATEGORY_VOICE,
                    data={
                        "status": result.get("status"),
                        "abort_success": result.get("abort_success"),
                        "aborted": result.get("aborted"),
                        "settled": result.get("settled"),
                        "conversation_reset": result.get("conversation_reset"),
                        "error": result.get("error"),
                    },
                )
                # The active request task emits the cancellation result after
                # submit_request() unwinds. Avoid overlapping TTS response frames.
                if result.get("status") != "cancelled":
                    _logger.error(
                        "voice_cancellation_unconfirmed",
                        data={"event_type": "voice_cancellation_unconfirmed", "error": result.get("error")},
                    )
            except Exception as exc:
                _logger.exception(
                    "voice_cancellation_failed",
                    data={"event_type": "voice_cancellation_failed", "error": str(exc)},
                )

        self._cancel_task = asyncio.create_task(cancel_active_request())
        # Do not await here: keep the frame processor available for subsequent
        # frames while the blocking Pi RPC abort and settlement wait are running.

    async def _run_request(self, text: str, direction: FrameDirection) -> None:
        loop = self._ensure_loop()
        await self.push_frame(LLMFullResponseStartFrame(), direction)

        scheduled_pushes: List[Future] = []
        scheduled_lock = threading.Lock()

        def on_text_delta(delta: str) -> None:
            future = asyncio.run_coroutine_threadsafe(self._push_text(delta), loop)
            with scheduled_lock:
                scheduled_pushes.append(future)

        def run_pi():
            return self._session.submit_request(
                text,
                input_channel="voice",
                streaming_behavior="stream",
                on_text_delta=on_text_delta,
            )

        try:
            result = await loop.run_in_executor(None, run_pi)
        except Exception as exc:  # Pi process failure or transport error
            _logger.error(
                "pi_execution_failed",
                data={"event_type": "pi_execution_failed", "error": str(exc)},
            )
            await self.push_frame(TextFrame(text="[ZYRAX: assistant execution failed]"), direction)
            await self.push_frame(LLMFullResponseEndFrame(), direction)
            return
        finally:
            # The active task reference is cleared below after output frames are
            # flushed, so a stop command can still identify the task during unwind.
            pass

        with scheduled_lock:
            pending_pushes = list(scheduled_pushes)
        if pending_pushes:
            push_results = await asyncio.gather(
                *(asyncio.wrap_future(future) for future in pending_pushes),
                return_exceptions=True,
            )
            for push_result in push_results:
                if isinstance(push_result, BaseException):
                    _logger.error(
                        "voice_text_frame_push_failed",
                        data={"event_type": "text_frame_push_failed", "error": repr(push_result)},
                    )

        status = result.get("status")
        error = result.get("error") or ""

        if status == "busy":
            await self.push_frame(TextFrame(text="[ZYRAX: assistant is busy, please try again]"), direction)
        elif status == "cancelled":
            await self.push_frame(TextFrame(text="[ZYRAX: execution cancelled]"), direction)
        elif status == "error":
            await self.push_frame(TextFrame(text=f"[ZYRAX: {error or 'execution failed'}]"), direction)

        await self.push_frame(LLMFullResponseEndFrame(), direction)

        await emit_event(
            EV_VOICE_RESPONSE_EMITTED,
            component="zyrax.voice.pi_boundary",
            session_id=self._session.session_id if self._session else None,
            message="voice response emitted",
            category=CATEGORY_VOICE,
            data={"status": status, "has_error": bool(error), "output_length": len(result.get("final_text", ""))},
        )

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)

        if not isinstance(frame, TranscriptionFrame):
            await self.push_frame(frame, direction)
            return

        text = frame.text.strip()
        if not text:
            return

        await emit_event(
            EV_VOICE_FRAME_RECEIVED,
            component="zyrax.voice.pi_boundary",
            session_id=self._session.session_id if self._session else None,
            message="voice transcription received",
            category=CATEGORY_VOICE,
            data={"text_length": len(text), "input_channel": "voice"},
        )

        if self._session is None:
            await self._emit_notice("[ZYRAX: Pi session is not available]", direction)
            return

        if _is_stop_command(text):
            await self._handle_stop(direction)
            return

        # Do not block Pipecat's frame-processing loop while Pi executes. This
        # lets a later Whisper transcription reach the stop-command branch.
        if self._active_request_task is not None and not self._active_request_task.done():
            await self._emit_notice("[ZYRAX: assistant is busy, please try again]", direction)
            return

        task = asyncio.create_task(self._run_request(text, direction))
        self._active_request_task = task

        def clear_active(completed_task: asyncio.Task) -> None:
            if self._active_request_task is completed_task:
                self._active_request_task = None

        task.add_done_callback(clear_active)
