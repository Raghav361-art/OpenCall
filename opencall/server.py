"""Local aiohttp server serving the OpenCall API, SSE events, and React UI."""

from __future__ import annotations

import asyncio
import json
import urllib.parse
from pathlib import Path
from typing import Any

from aiohttp import web

from .call_manager import CallManager
from .config import (
    DEFAULT_DISCLOSURE,
    Settings,
    delete_secret,
    get_secret_with_source,
    get_setting_with_source,
    load_env,
    public_settings_view,
    update_settings_file,
)
from .onboarding import ModelDownloader, TelegramAuthManager, test_groq_key
from .setup_check import run_setup_checks
from .storage import (
    read_call_history,
    read_instructions,
    read_messages,
    read_schedule,
    write_instructions,
    write_schedule,
)
from .tools import delete_or_toggle_tool, public_tools_view, validate_and_add_tool

ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
CSRF_HEADER = "X-OpenCall-UI"
SETTINGS_KEY: web.AppKey[Settings] = web.AppKey("settings", Settings)
MANAGER_KEY: web.AppKey[CallManager] = web.AppKey("manager", CallManager)
AUTH_KEY: web.AppKey[TelegramAuthManager] = web.AppKey("auth", TelegramAuthManager)
DOWNLOADER_KEY: web.AppKey[ModelDownloader] = web.AppKey("downloader", ModelDownloader)


def _host_only(raw_host: str) -> str:
    host = raw_host.strip().lower()
    if host.startswith("["):
        return host[1:].split("]", 1)[0]
    return host.split(":", 1)[0]


@web.middleware
async def security_middleware(
    request: web.Request,
    handler: Any,
) -> web.StreamResponse:
    """Restrict access to loopback hosts and block cross-site state changes."""
    if _host_only(request.host) not in ALLOWED_HOSTS:
        raise web.HTTPForbidden(text="Forbidden host")

    if request.method in ("POST", "PUT", "PATCH", "DELETE"):
        if request.headers.get(CSRF_HEADER) != "1":
            raise web.HTTPForbidden(text="Missing UI header")
        origin = request.headers.get("Origin")
        if origin:
            origin_host = _host_only(urllib.parse.urlsplit(origin).netloc)
            if origin_host not in ALLOWED_HOSTS:
                raise web.HTTPForbidden(text="Forbidden origin")
        sec_fetch = request.headers.get("Sec-Fetch-Site", "").lower()
        if sec_fetch == "cross-site":
            raise web.HTTPForbidden(text="Cross-site request blocked")

    response = await handler(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


async def _json_body(request: web.Request) -> dict[str, Any]:
    try:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


async def handle_state(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    manager = request.app[MANAGER_KEY]
    setup = run_setup_checks(settings)
    messages = read_messages(settings.messages_path)
    voice, _ = get_setting_with_source(settings.settings_path, "voice")
    default_greeting, _ = get_setting_with_source(settings.settings_path, "default_greeting")
    default_instructions, _ = get_setting_with_source(settings.settings_path, "system_instructions")
    return web.json_response(
        {
            "call": manager.snapshot(),
            "disclosure": DEFAULT_DISCLOSURE,
            "message_count": len(messages),
            "setup_ready": setup["ready"],
            "missing_count": sum(1 for c in setup["checks"] if not c["ok"]),
            "voice": str(voice),
            "default_greeting": str(default_greeting),
            "default_instructions": read_instructions(
                settings.instructions_path, str(default_instructions)
            ),
        }
    )


async def handle_setup(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    return web.json_response(run_setup_checks(settings))


async def handle_events(request: web.Request) -> web.StreamResponse:
    manager = request.app[MANAGER_KEY]
    response = web.StreamResponse(
        status=200,
        headers={
            "Content-Type": "text/event-stream",
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )
    await response.prepare(request)

    queue = manager.subscribe()
    try:
        initial = json.dumps({"type": "snapshot", **manager.snapshot()}, ensure_ascii=False)
        await response.write(f"data: {initial}\n\n".encode())
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=15.0)
                data = json.dumps(event, ensure_ascii=False)
                await response.write(f"data: {data}\n\n".encode())
            except TimeoutError:
                await response.write(b": keepalive\n\n")
    except (ConnectionResetError, asyncio.CancelledError):
        pass
    finally:
        manager.unsubscribe(queue)
    return response


async def handle_call_start(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    manager = request.app[MANAGER_KEY]
    body = await _json_body(request)
    instructions = str(body.get("instructions", "")).strip() or read_instructions(
        settings.instructions_path, settings.system_instructions
    )
    error = await manager.start(
        target=str(body.get("target", "")),
        greeting=str(body.get("greeting", "")),
        instructions=instructions,
    )
    if error:
        return web.json_response({"ok": False, "error": error}, status=400)
    return web.json_response({"ok": True})


async def handle_call_say(request: web.Request) -> web.Response:
    manager = request.app[MANAGER_KEY]
    body = await _json_body(request)
    ok = await manager.say(str(body.get("text", "")))
    if not ok:
        return web.json_response({"ok": False, "error": "No active call or empty message."}, status=400)
    return web.json_response({"ok": True})


async def handle_call_hangup(request: web.Request) -> web.Response:
    manager = request.app[MANAGER_KEY]
    ok = await manager.hangup()
    return web.json_response({"ok": ok})


async def handle_history(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    return web.json_response({"calls": read_call_history(settings.history_path)})


async def handle_messages(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    return web.json_response({"messages": read_messages(settings.messages_path)})


async def handle_get_schedule(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    return web.json_response({"text": read_schedule(settings.schedule_path)})


async def handle_save_schedule(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    body = await _json_body(request)
    saved = write_schedule(settings.schedule_path, str(body.get("text", "")))
    return web.json_response({"ok": True, "text": saved})


async def handle_get_instructions(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    text = read_instructions(settings.instructions_path, settings.system_instructions)
    return web.json_response({"text": text, "default_text": settings.system_instructions})


async def handle_save_instructions(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    body = await _json_body(request)
    saved = write_instructions(settings.instructions_path, str(body.get("text", "")))
    return web.json_response(
        {"ok": True, "text": saved or settings.system_instructions}
    )


async def handle_get_tools(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    return web.json_response(public_tools_view(settings.tools_path))


async def handle_add_tool(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    body = await _json_body(request)
    error = validate_and_add_tool(settings.tools_path, body)
    if error:
        return web.json_response({"ok": False, "error": error}, status=400)
    return web.json_response({"ok": True, "tools": public_tools_view(settings.tools_path)})


async def handle_delete_tool(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    name = request.match_info["name"].strip()
    delete_or_toggle_tool(settings.tools_path, name)
    return web.json_response({"ok": True, "tools": public_tools_view(settings.tools_path)})


async def handle_get_settings(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    return web.json_response(public_settings_view(settings.settings_path))


async def handle_update_settings(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    body = await _json_body(request)
    errors = update_settings_file(settings.settings_path, body)
    if errors:
        return web.json_response({"ok": False, "error": " ".join(errors)}, status=400)
    return web.json_response(
        {
            "ok": True,
            "message": "Saved. Changes apply from your next call.",
            **public_settings_view(settings.settings_path),
        }
    )


async def handle_delete_secret(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    key = request.match_info["key"].strip()
    error = delete_secret(settings.settings_path, key)
    if error:
        return web.json_response({"ok": False, "error": error}, status=400)
    return web.json_response({"ok": True, **public_settings_view(settings.settings_path)})


async def handle_test_groq(request: web.Request) -> web.Response:
    settings = request.app[SETTINGS_KEY]
    body = await _json_body(request)
    candidate = str(body.get("api_key", "")).strip()
    if not candidate:
        candidate, _ = get_secret_with_source(settings.settings_path, "groq_api_key")
    result = await test_groq_key(candidate)
    return web.json_response(result, status=200 if result["ok"] else 400)


async def handle_telegram_status(request: web.Request) -> web.Response:
    return web.json_response(request.app[AUTH_KEY].status())


async def handle_telegram_send_code(request: web.Request) -> web.Response:
    body = await _json_body(request)
    status_code, payload = await request.app[AUTH_KEY].send_code(str(body.get("phone", "")))
    return web.json_response(payload, status=status_code)


async def handle_telegram_verify(request: web.Request) -> web.Response:
    body = await _json_body(request)
    status_code, payload = await request.app[AUTH_KEY].verify(
        str(body.get("code", "")),
        str(body.get("password", "")),
    )
    return web.json_response(payload, status=status_code)


async def handle_telegram_logout(request: web.Request) -> web.Response:
    return web.json_response(await request.app[AUTH_KEY].logout())


async def handle_models_status(request: web.Request) -> web.Response:
    return web.json_response(request.app[DOWNLOADER_KEY].snapshot())


async def handle_models_download(request: web.Request) -> web.Response:
    downloader = request.app[DOWNLOADER_KEY]
    started = downloader.start()
    return web.json_response({"ok": True, "started": started, **downloader.snapshot()})


async def handle_spa(request: web.Request) -> web.StreamResponse:
    settings = request.app[SETTINGS_KEY]
    dist = settings.web_dist_dir.resolve()
    rel = request.match_info.get("tail", "").lstrip("/")
    if rel:
        candidate = (dist / rel).resolve()
        if candidate.is_relative_to(dist) and candidate.is_file():
            return web.FileResponse(candidate)
    index_file = dist / "index.html"
    if index_file.is_file():
        return web.FileResponse(index_file)
    return web.Response(
        status=503,
        text="OpenCall UI is not built yet. Run ./scripts/setup.sh to build web/dist.",
    )


def create_app(settings: Settings | None = None) -> web.Application:
    cfg = settings or Settings.from_env()
    cfg.ensure_dirs()
    manager = CallManager(cfg)
    auth = TelegramAuthManager(cfg)
    downloader = ModelDownloader(cfg)

    app = web.Application(middlewares=[security_middleware])
    app[SETTINGS_KEY] = cfg
    app[MANAGER_KEY] = manager
    app[AUTH_KEY] = auth
    app[DOWNLOADER_KEY] = downloader

    app.add_routes(
        [
            web.get("/api/state", handle_state),
            web.get("/api/setup", handle_setup),
            web.post("/api/setup/test-groq", handle_test_groq),
            web.get("/api/settings", handle_get_settings),
            web.post("/api/settings", handle_update_settings),
            web.delete("/api/settings/secrets/{key}", handle_delete_secret),
            web.get("/api/telegram/status", handle_telegram_status),
            web.post("/api/telegram/send-code", handle_telegram_send_code),
            web.post("/api/telegram/verify", handle_telegram_verify),
            web.post("/api/telegram/logout", handle_telegram_logout),
            web.get("/api/models/status", handle_models_status),
            web.post("/api/models/download", handle_models_download),
            web.get("/api/events", handle_events),
            web.post("/api/calls/start", handle_call_start),
            web.post("/api/calls/say", handle_call_say),
            web.post("/api/calls/hangup", handle_call_hangup),
            web.get("/api/history", handle_history),
            web.get("/api/messages", handle_messages),
            web.get("/api/schedule", handle_get_schedule),
            web.post("/api/schedule", handle_save_schedule),
            web.get("/api/instructions", handle_get_instructions),
            web.post("/api/instructions", handle_save_instructions),
            web.get("/api/tools", handle_get_tools),
            web.post("/api/tools", handle_add_tool),
            web.delete("/api/tools/{name}", handle_delete_tool),
            web.get("/", handle_spa),
            web.get("/app", handle_spa),
            web.get("/{tail:.*}", handle_spa),
        ]
    )

    async def on_cleanup(application: web.Application) -> None:
        await application[MANAGER_KEY].shutdown()
        await application[AUTH_KEY].shutdown()
        await application[DOWNLOADER_KEY].shutdown()

    app.on_cleanup.append(on_cleanup)
    return app


def main() -> None:
    load_env()
    settings = Settings.from_env()
    app = create_app(settings)
    print(f"OpenCall running at http://{settings.host}:{settings.port}", flush=True)
    web.run_app(app, host=settings.host, port=settings.port, print=None)


if __name__ == "__main__":
    main()
