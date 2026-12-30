"""Single-call subprocess lifecycle manager with SSE event broadcasting."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import time
from typing import Any

from .config import Settings, get_secret_with_source, known_env_secrets, redact_secrets
from .storage import TranscriptEntry, append_call_record, build_call_record

EVENT_PREFIX = "__SB_EVENT__:"


class CallManager:
    """Manages at most one manually initiated outgoing call process."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.proc: asyncio.subprocess.Process | None = None
        self.tasks: set[asyncio.Task[Any]] = set()
        self.logs: list[str] = []
        self.transcript: list[TranscriptEntry] = []
        self.phase: str = "idle"  # idle | loading | ringing | connected | ending
        self.last_node: str = "idle"
        self.current_target: str = ""
        self.started_at: float | None = None
        self.connected_at: float | None = None
        self.last_error: str = ""
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    @property
    def running(self) -> bool:
        return self.proc is not None and self.proc.returncode is None

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    def _broadcast(self, event: dict[str, Any]) -> None:
        for queue in list(self._subscribers):
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass

    def snapshot(self) -> dict[str, Any]:
        elapsed = 0
        if self.running and self.connected_at is not None:
            elapsed = max(0, int(time.time() - self.connected_at))
        return {
            "running": self.running,
            "phase": self.phase,
            "active_node": self.last_node,
            "target": self.current_target if self.running else "",
            "elapsed_seconds": elapsed,
            "last_error": self.last_error,
            "logs": self.logs[-200:],
            "transcript": [
                {"time": e.time, "role": e.role, "text": e.text} for e in self.transcript[-200:]
            ],
        }

    def _handle_event(self, payload: dict[str, Any]) -> None:
        kind = str(payload.get("event", ""))
        stamp = str(payload.get("time", time.strftime("%H:%M:%S")))
        if kind == "loading":
            self.phase = "loading"
            self.last_node = "tts"
        elif kind == "ringing":
            self.phase = "ringing"
            self.last_node = "caller"
        elif kind == "connected":
            self.phase = "connected"
            self.connected_at = time.time()
            self.last_node = "caller"
        elif kind in ("audio_in", "transcribing", "thinking", "tool_call", "synthesizing", "audio_out"):
            self.last_node = kind
        elif kind == "transcript":
            role = str(payload.get("role", "system"))
            text = redact_secrets(str(payload.get("text", "")), known_env_secrets())
            if text:
                self.transcript.append(TranscriptEntry(time=stamp, role=role, text=text))
        elif kind == "error":
            self.last_error = redact_secrets(str(payload.get("message", "")), known_env_secrets())
        elif kind == "ended":
            self.last_node = "idle"
        self._broadcast({"type": "call_event", **payload, "phase": self.phase})

    async def _pump(self, proc: asyncio.subprocess.Process, target: str) -> None:
        final_status = "completed"
        started = self.started_at or time.time()
        try:
            assert proc.stdout is not None
            while raw_line := await proc.stdout.readline():
                line = raw_line.decode(errors="replace").rstrip()
                if not line:
                    continue
                if line.startswith(EVENT_PREFIX):
                    try:
                        event = json.loads(line[len(EVENT_PREFIX) :])
                        if isinstance(event, dict):
                            if event.get("event") == "ended":
                                final_status = str(event.get("status", final_status))
                            self._handle_event(event)
                    except json.JSONDecodeError:
                        continue
                    continue
                if line.startswith(("PyTgCalls v", "Licensed under")):
                    continue
                safe = redact_secrets(line, known_env_secrets())
                self.logs.append(safe)
                if "TOOL:" in safe:
                    stamp = time.strftime("%H:%M:%S")
                    self.transcript.append(
                        TranscriptEntry(time=stamp, role="tool", text=safe.split("TOOL:", 1)[1].strip())
                    )
                self._broadcast({"type": "log", "line": safe})
            exit_code = await proc.wait()
            if exit_code not in (0, None) and final_status == "completed":
                final_status = "failed"
                msg = f"Call worker exited with code {exit_code}."
                self.last_error = msg
                self.logs.append(msg)
        finally:
            ended = time.time()
            self.phase = "idle"
            self.last_node = "idle"
            self.connected_at = None
            record = build_call_record(
                target=target,
                started_at=started,
                ended_at=ended,
                status=final_status,
                transcript=list(self.transcript),
            )
            append_call_record(self.settings.history_path, record)
            self._broadcast({"type": "call_ended", "record": record.to_dict()})

    def validate_can_start(self, target: str) -> str | None:
        if self.running:
            return "A call is already in progress. End it before starting another."
        cleaned = target.strip()
        if not cleaned or cleaned.startswith("-"):
            return "Enter a valid Telegram @username or phone number."
        missing = [
            label
            for key, label in (
                ("tg_api_id", "Telegram API ID"),
                ("tg_api_hash", "Telegram API hash"),
                ("groq_api_key", "Groq API key"),
            )
            if not get_secret_with_source(self.settings.settings_path, key)[0]
        ]
        if missing:
            return f"Missing configuration: {', '.join(missing)}. Open Setup to configure."
        if not self.settings.session_path.is_file():
            return "Telegram account not signed in. Open Setup or Settings to log in."
        if not self.settings.kokoro_model_path.is_file() or not self.settings.kokoro_voices_path.is_file():
            return "Kokoro model files are missing. Download them from Setup or Settings."
        return None

    async def start(
        self,
        *,
        target: str,
        greeting: str = "",
        instructions: str = "",
    ) -> str | None:
        error = self.validate_can_start(target)
        if error:
            return error

        cleaned_target = target.strip()
        env = dict(os.environ)
        env.pop("PROMPT", None)
        if instructions.strip():
            env["OPENCALL_SYSTEM_INSTRUCTIONS"] = instructions.strip()[:2000]

        cmd = [sys.executable, "-u", "-m", "opencall.call_worker", cleaned_target]
        if greeting.strip():
            cmd.append(greeting.strip()[:500])

        self.logs.clear()
        self.transcript.clear()
        self.last_error = ""
        self.phase = "loading"
        self.last_node = "caller"
        self.current_target = cleaned_target
        self.started_at = time.time()
        self.connected_at = None

        self.proc = await asyncio.create_subprocess_exec(
            *cmd,
            cwd=str(self.settings.root_dir),
            env=env,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        task = asyncio.create_task(self._pump(self.proc, cleaned_target))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        self._broadcast({"type": "call_started", "target": cleaned_target})
        return None

    async def say(self, text: str) -> bool:
        cleaned = " ".join(text.split())[:500]
        if not self.running or self.proc is None or self.proc.stdin is None or not cleaned:
            return False
        safe = redact_secrets(cleaned, known_env_secrets())
        self.proc.stdin.write((safe + "\n").encode("utf-8"))
        await self.proc.stdin.drain()
        return True

    async def hangup(self) -> bool:
        if not self.running or self.proc is None:
            return False
        proc = self.proc
        self.phase = "ending"
        self._broadcast({"type": "call_event", "event": "ending", "phase": "ending"})
        if self.connected_at is not None and proc.stdin is not None:
            proc.stdin.write(b"/bye\n")
            await proc.stdin.drain()
        else:
            proc.send_signal(signal.SIGINT)

        async def force_kill() -> None:
            await asyncio.sleep(10)
            if proc.returncode is None:
                proc.kill()

        task = asyncio.create_task(force_kill())
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)
        return True

    async def shutdown(self) -> None:
        if self.running and self.proc is not None:
            self.proc.send_signal(signal.SIGINT)
            try:
                await asyncio.wait_for(self.proc.wait(), timeout=6.0)
            except TimeoutError:
                self.proc.kill()
        for task in list(self.tasks):
            task.cancel()
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
