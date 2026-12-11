"""Pipecat voice gateway pipeline assembly for ZYRAX.

Assembles the voice processing pipeline from the Checkpoint 1 reference,
minus the old Qwen local LLM stage. A PiBoundaryProcessor stands in for
the future Pi Coding Agent integration.
"""

from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.frames.frames import (
    BotStartedSpeakingFrame,
    BotStoppedSpeakingFrame,
    Frame,
    InputAudioRawFrame,
)
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import (
    PipelineWorker,
    ProcessorUnusablePolicy,
)
from pipecat.processors.audio.vad_processor import VADProcessor
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.transports.local.audio import (
    LocalAudioTransport,
    LocalAudioTransportParams,
)
from pipecat.turns.user_stop.turn_analyzer_user_turn_stop_strategy import (
    TurnAnalyzerUserTurnStopStrategy,
)
from pipecat.turns.user_turn_processor import UserTurnProcessor
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from pipecat.workers.runner import WorkerRunner

from .latency import LatencyTracker
from .pi_boundary import PiBoundaryProcessor
from .stt import WhisperSTTService
from .tts import PiperTTSService
from zyrax.observability import (
    emit_event_sync,
    EV_PIPELINE_BUILT,
    EV_PIPELINE_STARTED,
    EV_PIPELINE_START_FAILED,
    EV_PIPELINE_SHUTDOWN,
    CATEGORY_VOICE,
)


class InputAudioGateProcessor(FrameProcessor):
    """Drops microphone InputAudioRawFrames before VADProcessor while bot is speaking."""

    def __init__(self):
        super().__init__()
        self._bot_speaking = False

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        if isinstance(frame, BotStartedSpeakingFrame):
            self._bot_speaking = True
        elif isinstance(frame, BotStoppedSpeakingFrame):
            self._bot_speaking = False
        elif self._bot_speaking and isinstance(frame, InputAudioRawFrame):
            return

        await super().process_frame(frame, direction)
        await self.push_frame(frame, direction)


def build_pipeline(latency: LatencyTracker, session=None):
    """Build the ZYRAX voice gateway Pipecat pipeline.

    Returns (pipeline, transport, piper_tts, whisper_stt) so the caller
    can wire the runner and access individual components.

    ``session`` is an optional ZYRAX Core Session (Pi RPC backend). When
    provided, the Pi boundary forwards transcriptions to Pi instead of echoing.
    """
    piper_tts = PiperTTSService(latency=latency)
    transport = LocalAudioTransport(
        LocalAudioTransportParams(
            audio_in_enabled=True,
            audio_in_sample_rate=16000,
            audio_out_enabled=True,
            audio_out_sample_rate=44100,
        )
    )

    emit_event_sync(
        EV_PIPELINE_BUILT,
        component="zyrax.voice.pipeline",
        message="voice pipeline built",
        category=CATEGORY_VOICE,
        data={"has_session": session is not None},
    )

    vad = VADProcessor(vad_analyzer=SileroVADAnalyzer())
    smart_turn = LocalSmartTurnAnalyzerV3(cpu_count=1)
    user_turn = UserTurnProcessor(
        user_turn_strategies=UserTurnStrategies(
            stop=[
                TurnAnalyzerUserTurnStopStrategy(
                    turn_analyzer=smart_turn,
                    wait_for_transcript=True,
                )
            ]
        )
    )

    input_gate = InputAudioGateProcessor()
    whisper_stt = WhisperSTTService(latency=latency, sample_rate=16000)
    pi_boundary = PiBoundaryProcessor(session=session)

    pipeline = Pipeline(
        [
            transport.input(),
            input_gate,
            vad,
            user_turn,
            whisper_stt,
            pi_boundary,
            piper_tts,
            transport.output(),
        ]
    )

    emit_event_sync(
        EV_PIPELINE_STARTED,
        component="zyrax.voice.pipeline",
        message="voice pipeline started",
        category=CATEGORY_VOICE,
        data={"has_session": session is not None, "components": 7},
    )

    return pipeline, transport, piper_tts, whisper_stt


def shutdown_pipeline(pipeline, transport, piper_tts, whisper_stt):
    """Shutdown the voice pipeline and emit observability event.

    Best-effort: any shutdown errors are caught and logged via observability
    event rather than propagated.
    """
    try:
        if pipeline is not None:
            try:
                pipeline.finish()
            except Exception:
                pass
        if transport is not None:
            try:
                transport.input()._source.terminate()
            except Exception:
                pass
    except Exception as exc:  # noqa: BLE001
        emit_event_sync(
            EV_PIPELINE_SHUTDOWN,
            component="zyrax.voice.pipeline",
            message="voice pipeline shutdown failed",
            category=CATEGORY_VOICE,
            level="ERROR",
            data={"error": str(exc)},
        )
        return

    emit_event_sync(
        EV_PIPELINE_SHUTDOWN,
        component="zyrax.voice.pipeline",
        message="voice pipeline shutdown completed",
        category=CATEGORY_VOICE,
    )


def build_worker(pipeline):
    """Build a PipelineWorker for the given pipeline."""
    return PipelineWorker(
        pipeline,
        processor_unusable_policy=ProcessorUnusablePolicy.END,
    )


def build_runner():
    """Build a WorkerRunner, handling SIGINT appropriately on Windows."""
    import sys

    return WorkerRunner(
        handle_sigint=False if sys.platform == "win32" else True
    )
