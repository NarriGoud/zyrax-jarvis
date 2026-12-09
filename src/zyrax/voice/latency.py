"""Monotonic per-turn latency tracker for the voice gateway.

Preserves the checkpoint's LatencyTracker timing behavior so migration
timing behavior is unchanged.
"""

import time
from datetime import datetime


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


class LatencyTracker:
    def __init__(self):
        self.turn_id: int = 0
        self.reported_turn_id: int = -1
        self.t_stt_done: float | None = None
        self.t_llm_start: float | None = None
        self.t_llm_first_token: float | None = None
        self.t_llm_end: float | None = None
        self.t_tts_first_frame: float | None = None

    def on_stt_done(self):
        self.t_stt_done = time.perf_counter()

    def on_llm_start(self):
        self.turn_id += 1
        self.t_llm_start = time.perf_counter()
        self.t_llm_first_token = None
        self.t_llm_end = None
        self.t_tts_first_frame = None

    def on_llm_token(self):
        if self.t_llm_start is not None and self.t_llm_first_token is None:
            self.t_llm_first_token = time.perf_counter()

    def on_llm_end(self):
        if self.t_llm_start is not None:
            self.t_llm_end = time.perf_counter()
            self.report()

    def on_tts_first_frame(self):
        if self.t_llm_start is not None and self.t_tts_first_frame is None:
            self.t_tts_first_frame = time.perf_counter()

    def report(self):
        if self.t_llm_start is None or self.reported_turn_id == self.turn_id:
            return
        self.reported_turn_id = self.turn_id
        ttft = (
            f"{max(0.0, (self.t_llm_first_token - self.t_llm_start) * 1000):.1f} ms"
            if self.t_llm_first_token is not None and self.t_llm_first_token >= self.t_llm_start
            else "N/A"
        )
        gen = (
            f"{max(0.0, (self.t_llm_end - self.t_llm_start) * 1000):.1f} ms"
            if self.t_llm_end is not None and self.t_llm_end >= self.t_llm_start
            else "N/A"
        )
        tts_frame = (
            f"{max(0.0, (self.t_tts_first_frame - self.t_stt_done) * 1000):.1f} ms"
            if (self.t_tts_first_frame is not None and self.t_stt_done is not None and self.t_tts_first_frame >= self.t_stt_done)
            else "N/A"
        )
        print(
            f"[{_ts()}] LATENCY (Turn {self.turn_id}) | LLM TTFT: {ttft} | LLM Total: {gen} | STT->First TTSAudioRawFrame: {tts_frame}",
            flush=True,
        )
