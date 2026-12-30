"""First-run readiness checks for OpenCall (supports settings.json + env overrides)."""

from __future__ import annotations

import platform
import shutil
import sys
from pathlib import Path
from typing import Any

from .config import SECRET_KEYS, Settings, get_secret_with_source


def ffmpeg_install_command() -> str:
    """Return the exact install command for the current OS."""
    system = platform.system().lower()
    if system == "darwin":
        return "brew install ffmpeg"
    if system == "linux":
        return "sudo apt update && sudo apt install -y ffmpeg"
    return "Install FFmpeg and add it to your PATH"


def _check_item(
    check_id: str,
    label: str,
    ok: bool,
    detail: str,
    hint: str = "",
    *,
    source: str = "",
    docs_url: str = "",
    install_command: str = "",
) -> dict[str, Any]:
    return {
        "id": check_id,
        "label": label,
        "ok": ok,
        "detail": detail,
        "hint": hint,
        "source": source,
        "docs_url": docs_url,
        "install_command": install_command,
    }


def _file_check(check_id: str, label: str, path: Path, hint: str) -> dict[str, Any]:
    exists = path.is_file() and path.stat().st_size > 0
    if exists:
        size_mb = path.stat().st_size / (1024 * 1024)
        detail = f"Found ({size_mb:.1f} MB)"
    else:
        detail = f"Missing: {path.name}"
    return _check_item(check_id, label, exists, detail, "" if exists else hint)


def run_setup_checks(settings: Settings) -> dict[str, Any]:
    """Check Python version, API keys, model files, Telegram login, and FFmpeg."""
    checks: list[dict[str, Any]] = []

    py_ok = sys.version_info >= (3, 12)
    checks.append(
        _check_item(
            "python",
            "Python 3.12+",
            py_ok,
            f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "" if py_ok else "Install Python 3.12 or newer.",
        )
    )

    secret_meta = {
        "groq_api_key": ("Groq API key", "https://console.groq.com/keys"),
        "tg_api_id": ("Telegram API ID", "https://my.telegram.org"),
        "tg_api_hash": ("Telegram API hash", "https://my.telegram.org"),
    }
    for key in ("groq_api_key", "tg_api_id", "tg_api_hash"):
        label, docs_url = secret_meta[key]
        val, source = get_secret_with_source(settings.settings_path, key)
        ok = bool(val)
        if source == "env":
            detail = f"Set via {SECRET_KEYS[key]} (read-only override)"
        elif source == "file":
            last4 = val[-4:] if len(val) >= 4 else ""
            detail = f"Saved in settings.json (ends in {last4})" if last4 else "Saved in settings.json"
        else:
            detail = "Not configured yet"
        checks.append(
            _check_item(
                f"secret_{key}",
                label,
                ok,
                detail,
                "" if ok else f"Add {label} in the Setup wizard or Settings page.",
                source=source,
                docs_url=docs_url,
            )
        )

    session_ok = settings.session_path.is_file() and settings.session_path.stat().st_size > 0
    checks.append(
        _check_item(
            "telegram_session",
            "Telegram user login",
            session_ok,
            "Signed in" if session_ok else "Not logged in",
            "" if session_ok else "Sign in with your phone number in the Setup wizard or Settings.",
        )
    )

    checks.append(
        _file_check(
            "kokoro_model",
            "Kokoro int8 model",
            settings.kokoro_model_path,
            "Download it directly from the Setup wizard or Settings page.",
        )
    )
    checks.append(
        _file_check(
            "kokoro_voices",
            "Kokoro voices file",
            settings.kokoro_voices_path,
            "Download it directly from the Setup wizard or Settings page.",
        )
    )

    ffmpeg_path = shutil.which("ffmpeg")
    install_cmd = ffmpeg_install_command()
    checks.append(
        _check_item(
            "ffmpeg",
            "FFmpeg",
            ffmpeg_path is not None,
            "Available on PATH" if ffmpeg_path else "Not found",
            "" if ffmpeg_path else f"Install FFmpeg in a terminal: {install_cmd}",
            install_command="" if ffmpeg_path else install_cmd,
        )
    )

    ready = all(c["ok"] for c in checks)
    return {"ready": ready, "checks": checks}


def main() -> int:
    from .config import load_env

    load_env()
    settings = Settings.from_env()
    result = run_setup_checks(settings)
    for item in result["checks"]:
        mark = "OK" if item["ok"] else "MISSING"
        print(f"[{mark:7}] {item['label']}: {item['detail']}")
        if item["hint"]:
            print(f"          -> {item['hint']}")
    return 0 if result["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
