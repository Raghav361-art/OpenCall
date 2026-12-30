"""Async Groq API client for Whisper transcription and GPT-OSS tool calling."""

from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from .config import known_env_secrets, redact_secrets

GROQ_STT_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"
STT_MODEL = "whisper-large-v3"
LLM_MODEL = "openai/gpt-oss-20b"

ToolRunner = Callable[[str, dict[str, Any]], Awaitable[str]]
LogFn = Callable[[str], None]
EventFn = Callable[[str, dict[str, object]], None]


def sanitize_tool_args(raw: str | dict[str, Any] | None) -> dict[str, Any]:
    """Parse tool arguments and drop empty keys emitted by some models."""
    if isinstance(raw, dict):
        parsed = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            loaded = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        parsed = loaded if isinstance(loaded, dict) else {}
    else:
        return {}
    return {str(k): v for k, v in parsed.items() if str(k).strip()}


def dedupe_repeated_reply(text: str) -> str:
    """Collapse an exact doubled reply string (seen occasionally in live calls)."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return ""
    length = len(cleaned)
    if length >= 8 and length % 2 == 0:
        half = length // 2
        if cleaned[:half] == cleaned[half:]:
            return cleaned[:half].strip()
    return cleaned


class GroqClient:
    """Lightweight aiohttp wrapper around Groq STT and Chat Completions."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        stt_lang: str = "",
        timeout_seconds: float = 30.0,
        log: LogFn | None = None,
        on_event: EventFn | None = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else os.getenv("GROQ_API_KEY", "")
        self._stt_lang = stt_lang
        self._timeout = aiohttp.ClientTimeout(total=timeout_seconds)
        self._log = log or (lambda _msg: None)
        self._on_event = on_event or (lambda _kind, _data: None)
        self._session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> GroqClient:
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        self._session = aiohttp.ClientSession(headers=headers, timeout=self._timeout)
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    def _require_session(self) -> aiohttp.ClientSession:
        if self._session is None:
            raise RuntimeError("GroqClient must be used as an async context manager.")
        return self._session

    def _safe_log(self, message: str) -> None:
        self._log(redact_secrets(message, known_env_secrets()))

    async def transcribe(self, wav_bytes: bytes) -> str:
        session = self._require_session()
        form = aiohttp.FormData()
        form.add_field("file", wav_bytes, filename="audio.wav", content_type="audio/wav")
        form.add_field("model", STT_MODEL)
        if self._stt_lang:
            form.add_field("language", self._stt_lang)
        async with session.post(GROQ_STT_URL, data=form) as resp:
            data = await resp.json()
            if resp.status != 200:
                err = data.get("error", {}).get("message", "Unknown error")
                self._safe_log(f"STT ERROR {resp.status}: {err}")
                return ""
            return str(data.get("text", "")).strip()

    async def _post_chat(self, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        session = self._require_session()
        async with session.post(GROQ_CHAT_URL, json=payload) as resp:
            data = await resp.json()
            return resp.status, data

    async def ask(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        run_tool: ToolRunner,
        *,
        max_rounds: int = 4,
    ) -> tuple[str, bool, bool]:
        """Run one conversation turn with tool calling.

        Returns (reply_text, should_hang_up, message_saved).
        """
        hang_up = False
        saved = False
        working = list(messages)

        for _ in range(max_rounds):
            self._on_event("thinking", {})
            body: dict[str, Any] = {
                "model": LLM_MODEL,
                "messages": working,
                "reasoning_effort": "low",
                "include_reasoning": False,
                "max_completion_tokens": 600,
            }
            if tools:
                body["tools"] = tools
                body["tool_choice"] = "auto"

            try:
                status, data = await self._post_chat(body)
                if status == 400 and "tool choice" in str(data.get("error", {}).get("message", "")).lower():
                    # Guard against Groq 400: "Tool choice is none, but model called a tool".
                    self._safe_log("LLM retrying without tools after tool_choice 400.")
                    body.pop("tools", None)
                    body.pop("tool_choice", None)
                    status, data = await self._post_chat(body)

                if status != 200:
                    err = data.get("error", {}).get("message", "Unknown error")
                    self._safe_log(f"LLM ERROR {status}: {err}")
                    break

                msg = data["choices"][0]["message"]
                calls = msg.get("tool_calls") or []
                if not calls:
                    reply = dedupe_repeated_reply(str(msg.get("content") or ""))
                    return reply, hang_up, saved

                working.append(
                    {
                        "role": "assistant",
                        "content": msg.get("content") or "",
                        "tool_calls": calls,
                    }
                )
                for call in calls:
                    fn = call.get("function", {})
                    name = str(fn.get("name", ""))
                    args = sanitize_tool_args(fn.get("arguments"))
                    self._on_event("tool_call", {"name": name})
                    result = await run_tool(name, args)
                    self._safe_log(f"TOOL: {name}" + (f" {args}" if args else ""))
                    hang_up = hang_up or name == "end_call"
                    saved = saved or result == "Message saved."
                    working.append(
                        {
                            "role": "tool",
                            "tool_call_id": call["id"],
                            "content": str(result)[:5000],
                        }
                    )
            except Exception as exc:
                self._safe_log(f"LLM ERROR: {type(exc).__name__}: {exc}")
                break

        return "", hang_up, saved
