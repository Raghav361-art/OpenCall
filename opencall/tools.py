"""Built-in, custom UI, and Python plugin tools with SSRF/HTTPS protections."""

from __future__ import annotations

import asyncio
import html.parser
import importlib.util
import inspect
import ipaddress
import json
import re
import socket
import time
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .config import Settings
from .storage import append_message, read_schedule

BUILT_IN_NAMES = ("end_call", "take_message", "get_time", "check_schedule")
VALID_KINDS = ("answer", "collect", "page", "api")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{1,40}$")
MAX_FETCH_BYTES = 2_000_000
FETCH_TIMEOUT = 8


def tool_schema(name: str, description: str, **props: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": props,
                "required": list(props),
            },
        },
    }


BUILT_IN_SCHEMAS: dict[str, dict[str, Any]] = {
    "end_call": tool_schema(
        "end_call",
        "Hang up. Use only after the other person says goodbye or asks to end the call.",
    ),
    "take_message": tool_schema(
        "take_message",
        "Save a message the other person wants passed on to the owner.",
        message={"type": "string"},
    ),
    "get_time": tool_schema("get_time", "Get the current local date and time."),
    "check_schedule": tool_schema(
        "check_schedule",
        "Read the owner's schedule to answer when they are busy or free.",
    ),
}


class _HTMLTextExtractor(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip > 0:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self.parts.append(data.strip())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """Block HTTP redirects so API keys are never forwarded to another host."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> Any:
        return None


def validate_https_url(url: str, *, resolve_dns: bool = False) -> str | None:
    """Return an error message if url is unsafe, or None when valid."""
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme != "https" or not parts.netloc:
        return "Use a full https:// address with a fixed host."
    if "{" in parts.netloc or "}" in parts.netloc:
        return "Host must be fixed (no placeholders in the domain)."
    host = parts.hostname or ""
    if not host or host.lower() in ("localhost", "localhost.localdomain"):
        return "Local or loopback hosts are not allowed."
    try:
        ip = ipaddress.ip_address(host)
        if not ip.is_global:
            return "Private or non-public IP addresses are not allowed."
    except ValueError:
        if resolve_dns:
            try:
                infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
            except OSError:
                return "Could not resolve host."
            for info in infos:
                addr = ipaddress.ip_address(info[4][0])
                if not addr.is_global:
                    return "Host resolves to a private or non-public IP address."
    return None


def fetch_remote(tool: dict[str, Any], query: str, *, resolve_dns: bool = True) -> str:
    """Fetch an HTTPS page or API tool safely off the audio event loop."""
    url_template = str(tool.get("url", ""))
    error = validate_https_url(url_template, resolve_dns=resolve_dns)
    if error:
        return f"Blocked URL: {error}"

    key = str(tool.get("key", ""))
    url = url_template.replace("{key}", urllib.parse.quote(key, safe=""))
    url = url.replace("{query}", urllib.parse.quote(query[:200], safe=""))

    headers = {"User-Agent": "OpenCall/0.1"}
    header_name = str(tool.get("header", "")).strip()
    if header_name and key:
        headers[header_name] = key

    handlers: list[Any] = [NoRedirect()] if key else []
    opener = urllib.request.build_opener(*handlers)
    request = urllib.request.Request(url, headers=headers)
    with opener.open(request, timeout=FETCH_TIMEOUT) as response:
        raw = response.read(MAX_FETCH_BYTES)
        body = raw.decode(errors="replace")
        is_html = "html" in response.headers.get("Content-Type", "").lower()

    if is_html:
        parser = _HTMLTextExtractor()
        parser.feed(body)
        body = " ".join(parser.parts)

    if key:
        body = body.replace(key, "[REDACTED]")
    return body[:5000]


def load_tool_config(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {"off": [], "custom": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"off": [], "custom": []}
    return {
        "off": [n for n in data.get("off", []) if n in BUILT_IN_NAMES],
        "custom": [t for t in data.get("custom", []) if isinstance(t, dict) and t.get("name")],
    }


def save_tool_config(path: Path, config: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(mode=0o600)
    path.chmod(0o600)
    path.write_text(json.dumps(config, indent=2), encoding="utf-8")


def validate_and_add_tool(path: Path, payload: dict[str, Any]) -> str | None:
    """Validate and save a custom tool. Returns error string or None."""
    name = str(payload.get("name", "")).strip()
    description = str(payload.get("description", "")).strip()[:300]
    kind = str(payload.get("kind", "")).strip()
    text = str(payload.get("text", "")).strip()[:2000]
    url = str(payload.get("url", "")).strip()
    header = str(payload.get("header", "")).strip()[:100]
    key = str(payload.get("key", "")).strip()

    if not NAME_RE.fullmatch(name) or name in BUILT_IN_NAMES:
        return "Name must be 2–41 lowercase letters, numbers, or underscores (and not built-in)."
    if not description or kind not in VALID_KINDS:
        return "Provide a description and valid tool type."
    if kind == "answer" and not text:
        return "Provide the fixed answer text."
    if kind in ("page", "api"):
        url_err = validate_https_url(url, resolve_dns=False)
        if url_err:
            return url_err
    else:
        url = header = key = ""

    config = load_tool_config(path)
    others = [t for t in config["custom"] if t["name"] != name]
    config["custom"] = others + [
        {
            "name": name,
            "description": description,
            "kind": kind,
            "text": text,
            "url": url,
            "header": header,
            "key": key,
        }
    ]
    save_tool_config(path, config)
    return None


def delete_or_toggle_tool(path: Path, name: str) -> None:
    config = load_tool_config(path)
    if name in BUILT_IN_NAMES:
        off = set(config["off"])
        off.symmetric_difference_update([name])
        config["off"] = sorted(off)
    else:
        config["custom"] = [t for t in config["custom"] if t["name"] != name]
    save_tool_config(path, config)


def discover_plugins(plugins_dir: Path | None = None) -> dict[str, Callable[..., Any]]:
    """Load public functions from Python modules inside opencall/plugins/."""
    directory = plugins_dir or (Path(__file__).resolve().parent / "plugins")
    found: dict[str, Callable[..., Any]] = {}
    if not directory.is_dir():
        return found
    for py_file in sorted(directory.glob("*.py")):
        if py_file.name.startswith("_"):
            continue
        mod_name = f"opencall_plugin_{py_file.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, py_file)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except Exception:
            continue
        for fn_name, fn in inspect.getmembers(module, inspect.isfunction):
            if fn.__module__ == mod_name and not fn_name.startswith("_"):
                found[fn_name] = fn
    return found


def public_tools_view(path: Path, plugins_dir: Path | None = None) -> dict[str, Any]:
    """Safe tool listing for the browser: never exposes keys or URLs."""
    config = load_tool_config(path)
    plugins = discover_plugins(plugins_dir)
    return {
        "built_in": list(BUILT_IN_NAMES),
        "off": config["off"],
        "custom": [
            {
                "name": t["name"],
                "description": t.get("description", ""),
                "kind": t.get("kind", "answer"),
            }
            for t in config["custom"]
        ],
        "python": [
            {"name": n, "description": (fn.__doc__ or n).strip().splitlines()[0]}
            for n, fn in sorted(plugins.items())
        ],
    }


class ToolRegistry:
    """Executes built-in, custom UI, and plugin tools without blocking audio."""

    def __init__(self, settings: Settings, *, plugins_dir: Path | None = None) -> None:
        self.settings = settings
        self.config = load_tool_config(settings.tools_path)
        self.custom = {t["name"]: t for t in self.config["custom"]}
        self.plugins = discover_plugins(plugins_dir)
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="sb-tool")

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    def schemas(self) -> list[dict[str, Any]]:
        result = [
            BUILT_IN_SCHEMAS[name]
            for name in BUILT_IN_NAMES
            if name not in self.config["off"]
        ]
        for tool in self.custom.values():
            props: dict[str, dict[str, Any]] = {}
            if tool.get("kind") == "collect":
                props["details"] = {"type": "string"}
            if "{query}" in str(tool.get("url", "")):
                props["query"] = {"type": "string"}
            result.append(tool_schema(tool["name"], tool.get("description", tool["name"]), **props))
        for name, fn in sorted(self.plugins.items()):
            props = {p: {"type": "string"} for p in inspect.signature(fn).parameters}
            result.append(tool_schema(name, (fn.__doc__ or name).strip(), **props))
        return result

    async def execute(self, name: str, args: dict[str, Any]) -> str:
        loop = asyncio.get_running_loop()
        if name in self.plugins:
            fn = self.plugins[name]
            sig = inspect.signature(fn)
            filtered = {k: str(v) for k, v in args.items() if k in sig.parameters}
            try:
                value = await asyncio.wait_for(
                    loop.run_in_executor(self._pool, lambda: fn(**filtered)),
                    timeout=10.0,
                )
                return str(value)[:5000]
            except Exception as exc:
                return f"Tool lookup failed ({type(exc).__name__})."

        custom = self.custom.get(name)
        if custom is not None:
            kind = custom.get("kind")
            if kind in ("page", "api"):
                query = str(args.get("query", ""))
                try:
                    return await asyncio.wait_for(
                        loop.run_in_executor(self._pool, lambda: fetch_remote(custom, query)),
                        timeout=10.0,
                    )
                except Exception:
                    return "That lookup failed."
            if kind == "answer":
                return str(custom.get("text", ""))
            details = str(args.get("details", "")).strip()[:1000]
            if not details:
                return "No details given."
            append_message(self.settings.messages_path, details, source=name)
            return "Message saved."

        # Built-in tools
        if name == "get_time":
            return time.strftime("%A %d %B %Y, %I:%M %p")
        if name == "check_schedule":
            return read_schedule(self.settings.schedule_path) or "The schedule is empty."
        if name == "take_message":
            msg = str(args.get("message", "")).strip()
            return "Message saved." if append_message(self.settings.messages_path, msg) else "No message given."
        if name == "end_call":
            return "The call will end after your reply. Say a short goodbye."
        return "Unknown tool."
