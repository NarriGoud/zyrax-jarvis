
"""Temporary echo boundary for validating STT -> TTS."""

from pipecat.frames.frames import (
    Frame,
    TextFrame,
    TranscriptionFrame,
    LLMFullResponseStartFrame,
    LLMFullResponseEndFrame,
)
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor


class PiBoundaryProcessor(FrameProcessor):
    def __init__(self):
        super().__init__()
        self._echo_mode = True

    async def process_frame(
        self, frame: Frame, direction: FrameDirection
    ):
        await super().process_frame(frame, direction)

        if isinstance(frame, TranscriptionFrame):
            text = frame.text.strip()

            if self._echo_mode and text:
                await self.push_frame(
                    LLMFullResponseStartFrame(),
                    direction,
                )
                await self.push_frame(
                    TextFrame(text=text),
                    direction,
                )
                await self.push_frame(
                    LLMFullResponseEndFrame(),
                    direction,
                )
            return

        await self.push_frame(frame, direction)
