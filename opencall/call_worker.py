"""Single-call worker process for OpenCall.

Communicates structured events to the parent server via stdout lines prefixed
with ``__SB_EVENT__:`` so the UI can drive live transcript and patch-cable animation.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config import (
    CALL_RULES,
    Settings,
    ensure_disclosure,
    get_secret_with_source,
    known_env_secrets,
    load_env,
    redact_secrets,
)
from .groq_client import GroqClient
from .listener import Listener
from .tools import ToolRegistry

EVENT_PREFIX = "__SB_EVENT__:"


def emit_event(kind: str, data: dict[str, Any] | None = None) -> None:
    payload = {"event": kind, "time": time.strftime("%H:%M:%S"), **(data or {})}
    print(EVENT_PREFIX + json.dumps(payload, ensure_ascii=False), flush=True)


def make_logger(settings: Settings) -> Callable[[str], None]:
    def log(message: str) -> None:
        safe = redact_secrets(message, known_env_secrets())
        line = f"[{time.strftime('%H:%M:%S')}] {safe}"
        print(line, flush=True)
        try:
            settings.logs_dir.mkdir(parents=True, exist_ok=True)
            with settings.call_log_path.open("a", encoding="utf-8") as handle:
                handle.write(f"{time.strftime('%Y-%m-%d')} {line}\n")
        except OSError:
            pass

    return log


async def conversation_loop(
    listener: Listener,
    replies: asyncio.Queue[str],
    greeting: str,
    instructions: str,
    groq: GroqClient,
    registry: ToolRegistry,
    *,
    log: Callable[[str], None],
) -> None:
    """Wait until caller finishes speaking, query Groq with tools, enqueue reply."""
    history: list[dict[str, Any]] = [{"role": "assistant", "content": greeting}]
    tool_schemas = registry.schemas()
    said: list[str] = []

    while True:
        if not said:
            said.append(await listener.heard.get())
        while listener.still_talking():
            await asyncio.sleep(0.1)
        while not listener.heard.empty():
            said.append(listener.heard.get_nowait())

        turn = {"role": "user", "content": " ".join(said)}
        system = {"role": "system", "content": f"{instructions}{CALL_RULES}"}
        reply, hang_up, saved = await groq.ask(
            [system, *history[-11:], turn],
            tool_schemas,
            registry.execute,
        )
        if not saved and (listener.still_talking() or not listener.heard.empty()):
            continue
        said = []
        reply = reply or ("Goodbye!" if hang_up else "Okay, noted." if saved else "")
        if reply:
            history.extend([turn, {"role": "assistant", "content": reply}])
            replies.put_nowait(reply)
        if hang_up:
            replies.put_nowait("/bye")


def _install_signal_handlers(
    loop: asyncio.AbstractEventLoop, stop_event: asyncio.Event, lines: asyncio.Queue[str]
) -> None:
    """Handle SIGINT/SIGTERM via an async event instead of interrupting C++ callbacks."""
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, lambda: (stop_event.set(), lines.put_nowait("/bye")))
        except NotImplementedError:
            pass


async def _leave_call_once(calls: Any, chat_id: int, state: dict[str, bool], log: Callable[[str], None]) -> None:
    if state.get("left"):
        return
    state["left"] = True
    try:
        await calls.leave_call(chat_id)
        log("HUNG UP")
    except Exception:
        pass


async def run_live_call(
    target: str,
    greeting_input: str,
    settings: Settings,
    *,
    client: Any | None = None,
    calls: Any | None = None,
    tts: Any | None = None,
    groq: GroqClient | None = None,
    stdin_enabled: bool = True,
) -> str:
    """Execute one Telegram call cleanly. Returns final status string."""
    log = make_logger(settings)
    greeting = ensure_disclosure(greeting_input)
    instructions = settings.system_instructions

    groq_key, _ = get_secret_with_source(settings.settings_path, "groq_api_key")
    if not groq_key and groq is None:
        log("ERROR: Groq API key is not configured.")
        emit_event("error", {"message": "Groq API key is not configured."})
        return "failed"

    if tts is None:
        if not settings.kokoro_model_path.is_file() or not settings.kokoro_voices_path.is_file():
            log("ERROR: Kokoro model files are missing. Download them in Setup or Settings.")
            emit_event("error", {"message": "Kokoro model files are missing."})
            return "failed"
        from kokoro_onnx import Kokoro

        log("Loading Kokoro...")
        emit_event("loading", {"stage": "tts"})
        tts = Kokoro(str(settings.kokoro_model_path), str(settings.kokoro_voices_path))

    owns_client = client is None
    if client is None:
        api_id, _ = get_secret_with_source(settings.settings_path, "tg_api_id")
        api_hash, _ = get_secret_with_source(settings.settings_path, "tg_api_hash")
        if not api_id or not api_hash:
            log("ERROR: Telegram API credentials are not configured.")
            emit_event("error", {"message": "Telegram API credentials are not configured."})
            return "failed"
        from telethon import TelegramClient

        session_stem = str(settings.session_path.with_suffix(""))
        client = TelegramClient(session_stem, int(api_id), api_hash)

    await client.start()
    if calls is None:
        from pytgcalls import PyTgCalls

        calls = PyTgCalls(client)
        await calls.start()

    from pytgcalls import filters
    from pytgcalls.exceptions import CallBusy, CallDeclined, CallDiscarded, TimedOutAnswer
    from pytgcalls.types import (
        CallConfig,
        ChatUpdate,
        Device,
        Direction,
        MediaStream,
        RecordStream,
        StreamEnded,
    )
    from pytgcalls.types.raw import AudioParameters

    user = await client.get_entity(target)
    registry = ToolRegistry(settings)
    listener = Listener(
        sample_rate=settings.sample_rate,
        threshold=settings.vad_threshold,
        pause_seconds=settings.pause_seconds,
        turn_seconds=settings.turn_seconds,
        on_event=emit_event,
    )
    lines: asyncio.Queue[str] = asyncio.Queue()
    ended = asyncio.Event()
    played = asyncio.Event()
    leave_state = {"left": False}
    status = "completed"

    @calls.on_update(filters.stream_frame(Direction.INCOMING, Device.MICROPHONE | Device.SPEAKER))
    async def on_audio(_: Any, update: Any) -> None:
        if update.chat_id == user.id:
            for frame in update.frames:
                listener.feed(frame.frame)

    @calls.on_update(filters.chat_update(ChatUpdate.Status.LEFT_CALL))
    async def on_left(_: Any, update: Any) -> None:
        if update.chat_id == user.id:
            leave_state["left"] = True
            ended.set()
            played.set()

    @calls.on_update(filters.stream_end())
    async def on_stream_end(_: Any, update: Any) -> None:
        if update.chat_id == user.id and update.stream_type == StreamEnded.Type.AUDIO:
            played.set()

    loop = asyncio.get_running_loop()
    _install_signal_handlers(loop, ended, lines)

    async def _run_with_groq(active_groq: GroqClient) -> str:
        nonlocal status
        jobs = [
            asyncio.create_task(listener.watch()),
            asyncio.create_task(
                listener.transcribe_loop(
                    active_groq.transcribe,
                    on_text=lambda t: (log(f"THEM: {t}"), emit_event("transcript", {"role": "caller", "text": t})),
                    on_error=lambda msg: (log(msg), emit_event("error", {"message": msg})),
                )
            ),
            asyncio.create_task(
                conversation_loop(listener, lines, greeting, instructions, active_groq, registry, log=log)
            ),
        ]
        stdin_added = False
        try:
            with tempfile.TemporaryDirectory() as tmp:
                import soundfile as sf

                counter = 0

                async def render(text: str) -> str:
                    nonlocal counter
                    counter += 1
                    emit_event("synthesizing", {})
                    path = str(Path(tmp) / f"{counter}.wav")
                    samples, rate = await asyncio.to_thread(tts.create, text, voice=settings.voice, lang="en-us")
                    sf.write(path, samples, rate)
                    return path

                async def play(path: str, text: str, config: Any = None) -> None:
                    played.clear()
                    emit_event("audio_out", {})
                    await calls.play(user.id, MediaStream(path, video_flags=MediaStream.Flags.IGNORE), config)
                    if config is not None:
                        await calls.record(user.id, RecordStream(True, AudioParameters(settings.sample_rate, 1)))
                        log("CONNECTED")
                        emit_event("connected", {"target": target})
                    safe_text = redact_secrets(text, known_env_secrets())
                    log(f"ME: {safe_text}")
                    emit_event("transcript", {"role": "ai", "text": safe_text})
                    await played.wait()

                first_path = await render(greeting)
                log(f"CALLING {target}...")
                emit_event("ringing", {"target": target})
                try:
                    await play(first_path, greeting, CallConfig(timeout=45))
                    if stdin_enabled:
                        loop.add_reader(sys.stdin, lambda: lines.put_nowait(sys.stdin.readline()))
                        stdin_added = True
                    while not ended.is_set():
                        getter = asyncio.create_task(lines.get())
                        waiter = asyncio.create_task(ended.wait())
                        await asyncio.wait({getter, waiter}, return_when=asyncio.FIRST_COMPLETED)
                        waiter.cancel()
                        if not getter.done():
                            getter.cancel()
                            break
                        raw = getter.result()
                        text = redact_secrets(raw.strip(), known_env_secrets())
                        if not raw or text == "/bye":
                            break
                        if text:
                            path = await render(text)
                            if not ended.is_set():
                                await play(path, text)
                except CallDeclined:
                    status = "declined"
                    log("DECLINED")
                except CallBusy:
                    status = "busy"
                    log("BUSY")
                except TimedOutAnswer:
                    status = "no_answer"
                    log("NO ANSWER")
                except CallDiscarded:
                    status = "failed"
                    log("CALL DISCARDED")
                except Exception as exc:
                    status = "failed"
                    log(f"ERROR: {type(exc).__name__}: {exc}")
                    emit_event("error", {"message": f"{type(exc).__name__}: {exc}"})
                finally:
                    if stdin_added:
                        try:
                            loop.remove_reader(sys.stdin)
                        except Exception:
                            pass
                    if ended.is_set() and leave_state["left"]:
                        log("OTHER SIDE HUNG UP")
                    else:
                        await _leave_call_once(calls, user.id, leave_state, log)
        finally:
            listener.flush()
            try:
                await asyncio.wait_for(listener.chunks.join(), timeout=5.0)
            except TimeoutError:
                pass
            for job in jobs:
                job.cancel()
            await asyncio.gather(*jobs, return_exceptions=True)
            registry.close()
            if owns_client:
                try:
                    await client.disconnect()
                except Exception:
                    pass
        emit_event("ended", {"status": status})
        return status

    if groq is not None:
        return await _run_with_groq(groq)
    async with GroqClient(api_key=groq_key, stt_lang=settings.stt_lang, log=log, on_event=emit_event) as managed_groq:
        return await _run_with_groq(managed_groq)


def _flush_stdio() -> None:
    """Flush stdout/stderr before bypassing C++ exit destructors."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.flush()
        except Exception:
            pass


def main() -> int:
    load_env()
    if len(sys.argv) < 2:
        print("Usage: python -m opencall.call_worker @username [greeting]", file=sys.stderr)
        return 2
    target = sys.argv[1].strip()
    greeting = " ".join(sys.argv[2:]).strip()
    settings = Settings.from_env()
    settings.ensure_dirs()
    try:
        status = asyncio.run(run_live_call(target, greeting, settings))
        return 0 if status in ("completed", "declined", "busy", "no_answer", "stopped") else 1
    except KeyboardInterrupt:
        return 130
    except Exception as exc:
        safe = redact_secrets(f"{type(exc).__name__}: {exc}", known_env_secrets())
        print(f"ERROR: {safe}", file=sys.stderr)
        emit_event("error", {"message": safe})
        return 1


if __name__ == "__main__":
    exit_code = main()
    _flush_stdio()
    # Workaround for ntgcalls C++ static destructors calling abort() during
    # __cxa_finalize on macOS exit() when PyTgCalls callbacks are registered.
    # This only runs in the call_worker subprocess; server.py and tests never
    # call os._exit().
    if "ntgcalls" in sys.modules:
        os._exit(exit_code)
    raise SystemExit(exit_code)
