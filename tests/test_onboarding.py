"""Mocked tests for opencall.onboarding (rate limits, no code/password persistence)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from opencall.config import Settings, update_settings_file
from opencall.onboarding import TelegramAuthManager, test_groq_key


class _FakeAuthClient:
    def __init__(self, *, is_bot: bool = False) -> None:
        self.is_bot = is_bot
        self.connected = False
        self.disconnected = False
        self.logged_out = False

    async def connect(self) -> None:
        self.connected = True

    async def send_code_request(self, _phone: str) -> SimpleNamespace:
        return SimpleNamespace(phone_code_hash="hash_123")

    async def sign_in(self, **_kwargs: object) -> None:
        return None

    async def get_me(self) -> SimpleNamespace:
        return SimpleNamespace(bot=self.is_bot)

    async def log_out(self) -> None:
        self.logged_out = True

    async def disconnect(self) -> None:
        self.disconnected = True


class _TestableAuthManager(TelegramAuthManager):
    def __init__(self, settings: Settings, fake_client: _FakeAuthClient, **kwargs) -> None:
        super().__init__(settings, **kwargs)
        self._fake_client = fake_client

    async def _create_client(self, _api_id: int, _api_hash: str) -> _FakeAuthClient:
        return self._fake_client


class TestOnboarding(unittest.IsolatedAsyncioTestCase):
    async def test_test_groq_key_rejects_empty(self) -> None:
        res = await test_groq_key("   ")
        self.assertFalse(res["ok"])

    async def test_telegram_login_rejects_bot_and_rate_limits(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(Path(tmp))
            settings.ensure_dirs()
            update_settings_file(
                settings.settings_path,
                {"tg_api_id": "12345", "tg_api_hash": "abcdef123456"},
            )
            fake = _FakeAuthClient(is_bot=True)
            mgr = _TestableAuthManager(settings, fake, max_attempts=2, window_seconds=60.0)

            code, payload = await mgr.send_code("+15551234567")
            self.assertEqual(code, 200)
            self.assertTrue(payload["ok"])

            code, payload = await mgr.verify("12345")
            self.assertEqual(code, 400)
            self.assertIn("Bot accounts", payload["error"])
            self.assertTrue(fake.logged_out)

            # Third attempt inside the window hits rate limit (429).
            code, payload = await mgr.send_code("+15551234567")
            self.assertEqual(code, 429)
            self.assertIn("Too many", payload["error"])

    async def test_telegram_logout_removes_session_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings.from_env(Path(tmp))
            settings.ensure_dirs()
            settings.session_path.write_bytes(b"fake-session")
            mgr = TelegramAuthManager(settings)
            self.assertTrue(mgr.status()["logged_in"])
            await mgr.logout()
            self.assertFalse(mgr.status()["logged_in"])
            self.assertFalse(settings.session_path.exists())


if __name__ == "__main__":
    unittest.main()
