"""Incoming PCM audio VAD, sentence chunking, and turn detection."""

from __future__ import annotations

import asyncio
import io
import time
import wave
from collections.abc import Awaitable, Callable

import numpy as np

EventCallback = Callable[[str, dict[str, object]], None]
TranscribeFn = Callable[[bytes], Awaitable[str]]


def pcm_to_wav(pcm: bytes, sample_rate: int = 16000) -> bytes:
    """Wrap raw mono 16-bit PCM bytes in a WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buf.getvalue()


class Listener:
    """Segments incoming caller audio into utterances and queues transcription."""

    def __init__(
        self,
        *,
        sample_rate: int = 16000,
        threshold: int = 400,
        pause_seconds: float = 0.8,
        turn_seconds: float = 2.0,
        min_voiced_seconds: float = 0.3,
        max_chunk_seconds: float = 15.0,
        on_event: EventCallback | None = None,
    ) -> None:
        self.sample_rate = sample_rate
        self.threshold = threshold
        self.pause_seconds = pause_seconds
        self.turn_seconds = turn_seconds
        self.min_voiced_seconds = min_voiced_seconds
        self.max_chunk_bytes = int(sample_rate * 2 * max_chunk_seconds)
        self._on_event = on_event or (lambda _kind, _data: None)

        self.chunks: asyncio.Queue[bytes] = asyncio.Queue()
        self.heard: asyncio.Queue[str] = asyncio.Queue()
        self.pending = 0
        self.buf = bytearray()
        self.voiced = 0.0
        self.last_voice = 0.0
        self._last_audio_event = 0.0

    def feed(self, pcm: bytes) -> None:
        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        if not samples.size:
            return
        rms = float(np.sqrt(np.mean(samples * samples)))
        loud = rms > self.threshold
        now = time.monotonic()
        if loud:
            self.voiced += samples.size / self.sample_rate
            self.last_voice = now
            if now - self._last_audio_event >= 0.25:
                self._last_audio_event = now
                level = min(1.0, rms / max(float(self.threshold) * 4.0, 1.0))
                self._on_event("audio_in", {"level": round(level, 2)})
        if loud or self.buf:
            self.buf.extend(pcm)
        if len(self.buf) >= self.max_chunk_bytes:
            self.flush()

    def flush(self) -> None:
        if self.voiced >= self.min_voiced_seconds and self.buf:
            self.pending += 1
            self.chunks.put_nowait(bytes(self.buf))
        self.buf.clear()
        self.voiced = 0.0

    def still_talking(self) -> bool:
        return (
            bool(self.buf)
            or self.pending > 0
            or (self.last_voice > 0.0 and time.monotonic() - self.last_voice < self.turn_seconds)
        )

    async def watch(self) -> None:
        while True:
            await asyncio.sleep(0.1)
            if self.buf and time.monotonic() - self.last_voice > self.pause_seconds:
                self.flush()

    async def transcribe_loop(
        self,
        transcribe: TranscribeFn,
        *,
        on_text: Callable[[str], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        while True:
            pcm = await self.chunks.get()
            try:
                self._on_event("transcribing", {})
                wav_bytes = pcm_to_wav(pcm, self.sample_rate)
                text = (await transcribe(wav_bytes)).strip()
                if text:
                    if on_text:
                        on_text(text)
                    self.heard.put_nowait(text)
            except Exception as exc:
                if on_error:
                    on_error(f"STT ERROR: {type(exc).__name__}: {exc}")
            finally:
                self.pending -= 1
                self.chunks.task_done()
