"""Tests for opencall.listener (sample audio only)."""

from __future__ import annotations

import asyncio
import unittest

import numpy as np

from opencall.listener import Listener, pcm_to_wav


def _tone(amplitude: int, seconds: float, rate: int = 16000) -> bytes:
    n = int(seconds * rate)
    samples = np.full(n, amplitude, dtype=np.int16)
    return samples.tobytes()


class TestListener(unittest.IsolatedAsyncioTestCase):
    def test_ignores_short_click_and_queues_speech(self) -> None:
        events: list[str] = []
        listener = Listener(threshold=400, min_voiced_seconds=0.3, on_event=lambda k, _d: events.append(k))
        listener.feed(_tone(1000, 0.1))
        listener.flush()
        self.assertEqual(listener.pending, 0)
        self.assertTrue(listener.chunks.empty())

        listener.feed(_tone(1000, 0.5))
        listener.flush()
        self.assertEqual(listener.pending, 1)
        self.assertFalse(listener.chunks.empty())
        self.assertIn("audio_in", events)

    def test_max_chunk_auto_flushes(self) -> None:
        listener = Listener(threshold=400, min_voiced_seconds=0.3, max_chunk_seconds=1.0)
        listener.feed(_tone(900, 1.1))
        self.assertEqual(listener.pending, 1)

    def test_pcm_to_wav_produces_valid_header(self) -> None:
        wav = pcm_to_wav(_tone(0, 0.1), sample_rate=16000)
        self.assertTrue(wav.startswith(b"RIFF"))
        self.assertIn(b"WAVE", wav[:16])

    async def test_transcribe_loop_emits_text_and_recovers_from_error(self) -> None:
        events: list[str] = []
        heard_log: list[str] = []
        errors: list[str] = []
        listener = Listener(on_event=lambda k, _d: events.append(k))

        async def fake_transcribe(wav: bytes) -> str:
            if len(heard_log) == 0 and not errors:
                errors.append("triggered")
                raise RuntimeError("boom")
            return "Hello from caller"

        listener.pending = 2
        listener.chunks.put_nowait(_tone(1000, 0.4))
        listener.chunks.put_nowait(_tone(1000, 0.4))

        task = asyncio.create_task(
            listener.transcribe_loop(
                fake_transcribe,
                on_text=heard_log.append,
                on_error=lambda msg: errors.append(msg),
            )
        )
        await asyncio.wait_for(listener.chunks.join(), timeout=2.0)
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)

        self.assertEqual(listener.pending, 0)
        self.assertEqual(heard_log, ["Hello from caller"])
        self.assertEqual(await listener.heard.get(), "Hello from caller")
        self.assertIn("transcribing", events)
        self.assertTrue(any("STT ERROR" in e for e in errors))


if __name__ == "__main__":
    unittest.main()
