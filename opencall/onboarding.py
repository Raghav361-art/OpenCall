"""Browser onboarding helpers: Groq key test, model download progress, and Telegram login."""

from __future__ import annotations

import asyncio
import os
import time
from collections import deque
from pathlib import Path
from typing import Any

import aiohttp

from .config import Settings, get_secret_with_source, redact_secrets

MODEL_BASE_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
MODEL_SPECS: tuple[tuple[str, int], ...] = (
    ("kokoro-v1.0.int8.onnx", 50_000_000),
    ("voices-v1.0.bin", 20_000_000),
)
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"


async def test_groq_key(api_key: str, *, timeout_seconds: float = 10.0) -> dict[str, Any]:
    """Verify a Groq API key with a lightweight GET /models check."""
    cleaned = api_key.strip()
    if not cleaned:
        return {"ok": False, "message": "Enter a Groq API key first."}
    timeout = aiohttp.ClientTimeout(total=timeout_seconds)
    headers = {"Authorization": f"Bearer {cleaned}"}
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(GROQ_MODELS_URL, headers=headers) as resp:
                if resp.status == 200:
                    return {"ok": True, "message": "Groq API key works."}
                if resp.status == 401:
                    return {"ok": False, "message": "Groq rejected this API key (401)."}
                return {"ok": False, "message": f"Groq returned HTTP {resp.status}."}
    except Exception as exc:
        safe = redact_secrets(f"{type(exc).__name__}", (cleaned,))
        return {"ok": False, "message": f"Could not reach Groq ({safe})."}


class ModelDownloader:
    """Downloads Kokoro ONNX files atomically with live byte progress."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.state: str = "idle"  # idle | downloading | completed | error
        self.current_file: str = ""
        self.downloaded_bytes: int = 0
        self.total_bytes: int = 0
        self.error: str = ""
        self._task: asyncio.Task[None] | None = None

    def snapshot(self) -> dict[str, Any]:
        percent = (
            min(100, int((self.downloaded_bytes / self.total_bytes) * 100))
            if self.total_bytes > 0
            else (100 if self.state == "completed" else 0)
        )
        return {
            "state": self.state,
            "current_file": self.current_file,
            "downloaded_bytes": self.downloaded_bytes,
            "total_bytes": self.total_bytes,
            "percent": percent,
            "error": self.error,
            "files": [
                {
                    "name": name,
                    "present": (self.settings.models_dir / name).is_file()
                    and (self.settings.models_dir / name).stat().st_size >= min_bytes,
                }
                for name, min_bytes in MODEL_SPECS
            ],
        }

    def start(self) -> bool:
        if self._task is not None and not self._task.done():
            return False
        self.state = "downloading"
        self.error = ""
        self.downloaded_bytes = 0
        self.total_bytes = 0
        self.current_file = ""
        self._task = asyncio.create_task(self._run())
        return True

    async def _run(self) -> None:
        self.settings.models_dir.mkdir(parents=True, exist_ok=True)
        timeout = aiohttp.ClientTimeout(total=600)
        try:
            async with aiohttp.ClientSession(timeout=timeout) as session:
                for name, min_bytes in MODEL_SPECS:
                    dest = self.settings.models_dir / name
                    if dest.is_file() and dest.stat().st_size >= min_bytes:
                        continue
                    self.current_file = name
                    self.downloaded_bytes = 0
                    self.total_bytes = 0
                    part = self.settings.models_dir / f".{name}.part"
                    url = f"{MODEL_BASE_URL}/{name}"
                    try:
                        async with session.get(url) as resp:
                            if resp.status != 200:
                                raise RuntimeError(f"Download failed for {name} (HTTP {resp.status}).")
                            self.total_bytes = int(resp.headers.get("Content-Length", "0") or 0)
                            with part.open("wb") as handle:
                                async for chunk in resp.content.iter_chunked(128 * 1024):
                                    handle.write(chunk)
                                    self.downloaded_bytes += len(chunk)
                        if part.stat().st_size < min_bytes:
                            raise RuntimeError(f"Downloaded {name} was unexpectedly small.")
                        os.replace(part, dest)
                    except Exception:
                        try:
                            part.unlink(missing_ok=True)
                        except OSError:
                            pass
                        raise
            self.state = "completed"
            self.current_file = ""
        except Exception as exc:
            self.state = "error"
            self.error = str(exc) or type(exc).__name__

    async def shutdown(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)


class TelegramAuthManager:
    """Rate-limited browser login/logout for Telegram user accounts (never stores codes/2FA)."""

    def __init__(self, settings: Settings, *, max_attempts: int = 5, window_seconds: float = 60.0) -> None:
        self.settings = settings
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: deque[float] = deque()
        self._client: Any | None = None
        self._phone: str = ""
        self._phone_code_hash: str = ""
        self._needs_password: bool = False

    def _check_rate_limit(self) -> str | None:
        now = time.monotonic()
        while self._attempts and now - self._attempts[0] > self.window_seconds:
            self._attempts.popleft()
        if len(self._attempts) >= self.max_attempts:
            return "Too many login attempts. Please wait a minute and try again."
        self._attempts.append(now)
        return None

    def _session_exists(self) -> bool:
        return self.settings.session_path.is_file() and self.settings.session_path.stat().st_size > 0

    def status(self) -> dict[str, Any]:
        return {
            "logged_in": self._session_exists(),
            "pending_code": bool(self._client is not None and self._phone_code_hash),
            "needs_password": self._needs_password,
        }

    def _credentials(self) -> tuple[str, str]:
        api_id, _ = get_secret_with_source(self.settings.settings_path, "tg_api_id")
        api_hash, _ = get_secret_with_source(self.settings.settings_path, "tg_api_hash")
        return api_id, api_hash

    async def _create_client(self, api_id: int, api_hash: str) -> Any:
        from telethon import TelegramClient

        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        session_stem = str(self.settings.session_path.with_suffix(""))
        return TelegramClient(session_stem, api_id, api_hash)

    async def _reset_pending(self) -> None:
        client, self._client = self._client, None
        self._phone = ""
        self._phone_code_hash = ""
        self._needs_password = False
        if client is not None:
            try:
                await client.disconnect()
            except Exception:
                pass

    async def send_code(self, phone: str) -> tuple[int, dict[str, Any]]:
        limit_err = self._check_rate_limit()
        if limit_err:
            return 429, {"ok": False, "error": limit_err}
        cleaned_phone = phone.strip()
        if not cleaned_phone or len(cleaned_phone) < 7:
            return 400, {"ok": False, "error": "Enter a valid phone number including country code."}
        api_id, api_hash = self._credentials()
        if not api_id.isdigit() or not api_hash:
            return 400, {"ok": False, "error": "Save your Telegram API ID and API hash first."}

        await self._reset_pending()
        try:
            client = await self._create_client(int(api_id), api_hash)
            await client.connect()
            sent = await client.send_code_request(cleaned_phone)
            self._client = client
            self._phone = cleaned_phone
            self._phone_code_hash = sent.phone_code_hash
            self._needs_password = False
            return 200, {"ok": True, "message": "Login code sent via Telegram."}
        except Exception as exc:
            await self._reset_pending()
            return 400, {"ok": False, "error": f"Could not send code ({type(exc).__name__})."}

    async def verify(self, code: str, password: str = "") -> tuple[int, dict[str, Any]]:
        limit_err = self._check_rate_limit()
        if limit_err:
            return 429, {"ok": False, "error": limit_err}
        if self._client is None or not self._phone_code_hash:
            return 400, {"ok": False, "error": "Request a login code first."}

        from telethon.errors import SessionPasswordNeededError

        client = self._client
        try:
            if self._needs_password:
                if not password:
                    return 400, {"ok": False, "needs_password": True, "error": "Enter your two-step password."}
                await client.sign_in(password=password)
            else:
                cleaned_code = code.strip()
                if not cleaned_code:
                    return 400, {"ok": False, "error": "Enter the login code sent by Telegram."}
                await client.sign_in(
                    phone=self._phone,
                    code=cleaned_code,
                    phone_code_hash=self._phone_code_hash,
                )
            me = await client.get_me()
            if getattr(me, "bot", False):
                await client.log_out()
                await self._reset_pending()
                return 400, {"ok": False, "error": "Bot accounts cannot make calls. Use a personal phone number."}
            if self.settings.session_path.is_file():
                os.chmod(self.settings.session_path, 0o600)
            await self._reset_pending()
            return 200, {"ok": True, "logged_in": True, "message": "Signed in to Telegram."}
        except SessionPasswordNeededError:
            self._needs_password = True
            return 200, {
                "ok": False,
                "needs_password": True,
                "message": "Two-step verification is enabled. Enter your password.",
            }
        except Exception as exc:
            return 400, {"ok": False, "error": f"Sign-in failed ({type(exc).__name__})."}

    async def logout(self) -> dict[str, Any]:
        await self._reset_pending()
        session_file = self.settings.session_path
        journal_file = Path(f"{session_file}-journal")
        for path in (session_file, journal_file):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
        return {"ok": True, "logged_in": False, "message": "Signed out and local session removed."}

    async def shutdown(self) -> None:
        await self._reset_pending()
