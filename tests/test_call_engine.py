"""Tests for call_worker and call_manager with mocked Telegram/Kokoro/Groq."""

from __future__ import annotations

import asyncio
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from opencall.call_manager import CallManager
from opencall.call_worker import conversation_loop, run_live_call
from opencall.config import DEFAULT_DISCLOSURE, Settings
from opencall.listener import Listener
from opencall.tools import ToolRegistry


class _FakeClient:
    def __init__(self) -> None:
        self.started = False
        self.disconnected = False

    async def start(self) -> None:
        self.started = True

    async def get_entity(self, target: str) -> SimpleNamespace:
        return SimpleNamespace(id=42, username=target.lstrip("@"))

    async def disconnect(self) -> None:
        self.disconnected = True


class _FakeCalls:
    def __init__(self) -> None:
        self.handlers: list[object] = []
        self.played: list[str] = []
        self.left: list[int] = []
        self.recorded = False

    def on_update(self, _flt: object):
        def decorator(fn):
            self.handlers.append(fn)
            return fn

        return decorator

    async def play(self, _chat_id: int, _stream: object, _config: object = None) -> None:
        self.played.append("audio")
        # Immediately fire stream_end handler to avoid hanging in unit test.
        for fn in self.handlers:
            if getattr(fn, "__name__", "") == "on_stream_end":
                from pytgcalls.types import StreamEnded

                await fn(None, SimpleNamespace(chat_id=42, stream_type=StreamEnded.Type.AUDIO))

    async def record(self, _chat_id: int, _stream: object) -> None:
        self.recorded = True

    async def leave_call(self, chat_id: int) -> None:
        self.left.append(chat_id)


class _FakeTTS:
    def __init__(self) -> None:
        self.texts: list[str] = []

    def create(self, text: str, voice: str = "af_heart", lang: str = "en-us"):
        self.texts.append(text)
        return np.zeros(160, dtype=np.float32), 24000


class _FakeGroq:
    async def transcribe(self, _wav: bytes) -> str:
        return ""

    async def ask(self, messages, _tools, _run_tool):
        return "Goodbye from the mock assistant!", True, False


class TestCallEngine(unittest.IsolatedAsyncioTestCase):
    async def test_conversation_loop_triggers_goodbye(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(Path(tmp))
            settings.ensure_dirs()
            listener = Listener(turn_seconds=0.0)
            replies: asyncio.Queue[str] = asyncio.Queue()
            registry = ToolRegistry(settings)
            listener.heard.put_nowait("Thanks, bye!")

            task = asyncio.create_task(
                conversation_loop(
                    listener,
                    replies,
                    "Hello! AI here.",
                    "Be polite.",
                    _FakeGroq(),  # type: ignore[arg-type]
                    registry,
                    log=lambda _m: None,
                )
            )
            first = await asyncio.wait_for(replies.get(), timeout=2.0)
            second = await asyncio.wait_for(replies.get(), timeout=2.0)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            registry.close()

            self.assertEqual(first, "Goodbye from the mock assistant!")
            self.assertEqual(second, "/bye")

    async def test_run_live_call_enforces_disclosure_and_cleans_up(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(Path(tmp))
            settings.ensure_dirs()
            fake_client = _FakeClient()
            fake_calls = _FakeCalls()
            fake_tts = _FakeTTS()

            # Schedule caller saying bye right after start via fake left event.
            async def trigger_left() -> None:
                await asyncio.sleep(0.05)
                for fn in fake_calls.handlers:
                    if getattr(fn, "__name__", "") == "on_left":
                        await fn(None, SimpleNamespace(chat_id=42))

            left_task = asyncio.create_task(trigger_left())
            with patch.dict(os.environ, {"GROQ_API_KEY": "gsk_mock_only"}, clear=False):
                status = await run_live_call(
                    "@example_user",
                    "Hi Jordan, checking in.",
                    settings,
                    client=fake_client,
                    calls=fake_calls,
                    tts=fake_tts,
                    groq=_FakeGroq(),  # type: ignore[arg-type]
                    stdin_enabled=False,
                )
            await left_task

            self.assertEqual(status, "completed")
            self.assertTrue(fake_client.started)
            self.assertTrue(fake_calls.recorded)
            self.assertTrue(fake_tts.texts[0].startswith(DEFAULT_DISCLOSURE))

    def test_call_manager_validates_missing_keys_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(Path(tmp))
            settings.ensure_dirs()
            mgr = CallManager(settings)
            with patch.dict(os.environ, {}, clear=True):
                self.assertIn("Missing configuration", mgr.validate_can_start("@example_user") or "")
            self.assertIn("valid Telegram", mgr.validate_can_start("") or "")
            self.assertIn("valid Telegram", mgr.validate_can_start("-100123") or "")

    def test_call_manager_redacts_secrets_in_events(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(Path(tmp))
            settings.ensure_dirs()
            mgr = CallManager(settings)
            fake_key = "gsk_" + "X" * 32
            mgr._handle_event({"event": "transcript", "role": "ai", "text": f"Key {fake_key}"})
            snap = mgr.snapshot()
            self.assertNotIn(fake_key, snap["transcript"][0]["text"])
            self.assertIn("[REDACTED]", snap["transcript"][0]["text"])


if __name__ == "__main__":
    unittest.main()
