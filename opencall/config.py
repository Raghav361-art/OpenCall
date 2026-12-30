"""Configuration, atomic settings.json store, optional .env overrides, and secret redaction."""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent

DEFAULT_DISCLOSURE = "Hello! I am an AI assistant, and this call is transcribed."
DEFAULT_GREETING = f"{DEFAULT_DISCLOSURE} Can you hear me?"
DEFAULT_SYSTEM_INSTRUCTIONS = "You are a helpful, friendly voice assistant."
CALL_RULES = (
    " You are on a live phone call. Reply in one or two short spoken English sentences, "
    "with no lists, emojis, or formatting. You are an AI: say so clearly if asked."
)

# Secret keys: write-only from the browser; env vars override settings.json as read-only.
SECRET_KEYS: dict[str, str] = {
    "tg_api_id": "TG_API_ID",
    "tg_api_hash": "TG_API_HASH",
    "groq_api_key": "GROQ_API_KEY",
}
REQUIRED_ENV_KEYS = ("TG_API_ID", "TG_API_HASH", "GROQ_API_KEY")

# Keys that must never be persisted to disk (e.g., Telegram login code / 2FA password).
FORBIDDEN_SETTING_KEYS = frozenset(
    {"code", "login_code", "phone_code", "password", "two_step_password", "2fa_password"}
)

# Non-secret keys: (env_var_name, default_value, kind)
NON_SECRET_DEFAULTS: dict[str, tuple[str, Any, str]] = {
    "voice": ("OPENCALL_VOICE", "af_heart", "str"),
    "stt_lang": ("OPENCALL_STT_LANG", "", "str"),
    "vad_threshold": ("OPENCALL_VAD_THRESHOLD", 400, "int"),
    "pause_seconds": ("OPENCALL_PAUSE_SECONDS", 0.8, "float"),
    "turn_seconds": ("OPENCALL_TURN_SECONDS", 2.0, "float"),
    "system_instructions": ("OPENCALL_SYSTEM_INSTRUCTIONS", DEFAULT_SYSTEM_INSTRUCTIONS, "str"),
    "default_greeting": ("OPENCALL_DEFAULT_GREETING", DEFAULT_GREETING, "str"),
}

_SECRET_PATTERNS = (
    re.compile(r"\bgsk_[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),
    re.compile(r"\bBearer\s+[A-Za-z0-9._-]{16,}\b", re.IGNORECASE),
)

_ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)\s*$")


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse an optional .env file without shell execution."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = _ENV_LINE.match(line)
        if not match:
            continue
        key, val = match.group(1), match.group(2).strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        values[key] = val
    return values


def load_env(env_path: Path | None = None, *, override: bool = False) -> dict[str, str]:
    """Load optional env overrides from .env (ignores PROMPT, reserved by zsh)."""
    path = env_path or (ROOT_DIR / ".env")
    loaded = parse_env_file(path)
    for key, value in loaded.items():
        if key == "PROMPT":
            continue
        if override or key not in os.environ:
            os.environ[key] = value
    return loaded


def redact_secrets(text: str, extra_secrets: tuple[str, ...] = ()) -> str:
    """Mask known API keys and any explicitly provided secret strings."""
    result = text
    for secret in extra_secrets:
        if secret and len(secret) >= 6:
            result = result.replace(secret, "[REDACTED]")
    for pattern in _SECRET_PATTERNS:
        result = pattern.sub("[REDACTED]", result)
    return result


def ensure_disclosure(greeting: str | None) -> str:
    """Ensure every call opens with an AI + transcription disclosure."""
    cleaned = " ".join((greeting or "").split())
    if not cleaned:
        return DEFAULT_GREETING
    lower = cleaned.lower()
    has_ai = bool(re.search(r"\b(ai|artificial intelligence)\b", lower))
    has_transcript = "transcrib" in lower
    if has_ai and has_transcript:
        return cleaned
    return f"{DEFAULT_DISCLOSURE} {cleaned}"


def read_settings_file(path: Path) -> dict[str, Any]:
    """Read data/settings.json safely, returning {} if missing or unreadable."""
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def write_settings_file(path: Path, data: dict[str, Any]) -> None:
    """Write data/settings.json atomically with chmod 600."""
    path.parent.mkdir(parents=True, exist_ok=True)
    sanitized = {k: v for k, v in data.items() if k not in FORBIDDEN_SETTING_KEYS}
    payload = json.dumps(sanitized, indent=2, ensure_ascii=False) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=str(path.parent))
    try:
        os.chmod(tmp_name, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
        os.chmod(path, 0o600)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _coerce_non_secret(key: str, raw: Any) -> Any:
    _env_name, default, kind = NON_SECRET_DEFAULTS[key]
    if kind == "int":
        value = int(raw)
        if key == "vad_threshold":
            return max(50, min(5000, value))
        return value
    if kind == "float":
        value = float(raw)
        if key == "pause_seconds":
            return max(0.2, min(5.0, value))
        if key == "turn_seconds":
            return max(0.2, min(10.0, value))
        return value
    text = str(raw).strip()
    if key == "system_instructions":
        return text[:2000] or default
    if key == "default_greeting":
        return text[:500] or default
    if key == "voice":
        return text[:64] or default
    if key == "stt_lang":
        return text[:16]
    return text


def get_secret_with_source(path: Path, key: str) -> tuple[str, str]:
    """Return (value, source) where source is 'env', 'file', or 'none'."""
    env_name = SECRET_KEYS[key]
    env_val = os.getenv(env_name, "").strip()
    if env_val:
        return env_val, "env"
    file_val = str(read_settings_file(path).get(key, "")).strip()
    if file_val:
        return file_val, "file"
    return "", "none"


def get_setting_with_source(path: Path, key: str) -> tuple[Any, str]:
    """Return (value, source) where source is 'env', 'file', or 'default'."""
    env_name, default, _kind = NON_SECRET_DEFAULTS[key]
    env_val = os.getenv(env_name)
    if env_val is not None and env_val.strip() != "":
        try:
            return _coerce_non_secret(key, env_val), "env"
        except ValueError:
            return default, "default"
    data = read_settings_file(path)
    if key in data and data[key] is not None:
        try:
            return _coerce_non_secret(key, data[key]), "file"
        except ValueError:
            return default, "default"
    return default, "default"


def update_settings_file(path: Path, updates: dict[str, Any]) -> list[str]:
    """Validate and persist updates to data/settings.json.

    Returns a list of error strings if any field is invalid; writes nothing on error.
    Env-overridden fields are ignored (read-only from the browser).
    Forbidden keys (login codes, 2FA passwords) are always stripped.
    """
    errors: list[str] = []
    current = read_settings_file(path)
    # Strip any forbidden keys that might somehow exist.
    for forbidden in FORBIDDEN_SETTING_KEYS:
        current.pop(forbidden, None)

    for key, raw in updates.items():
        if key in FORBIDDEN_SETTING_KEYS:
            continue
        if key in SECRET_KEYS:
            env_name = SECRET_KEYS[key]
            if os.getenv(env_name, "").strip():
                continue  # Env override is read-only.
            value = "" if raw is None else str(raw).strip()
            if not value:
                continue  # Use delete_secret() to explicitly remove a key.
            if key == "tg_api_id" and not value.isdigit():
                errors.append("Telegram API ID must be a number.")
                continue
            current[key] = value
        elif key in NON_SECRET_DEFAULTS:
            env_name = NON_SECRET_DEFAULTS[key][0]
            if os.getenv(env_name, "").strip():
                continue  # Env override is read-only.
            try:
                current[key] = _coerce_non_secret(key, raw)
            except (TypeError, ValueError):
                errors.append(f"Invalid value for {key}.")

    if errors:
        return errors
    write_settings_file(path, current)
    return []


def delete_secret(path: Path, key: str) -> str | None:
    """Remove a write-only secret from data/settings.json. Returns error or None."""
    if key not in SECRET_KEYS:
        return "Unknown secret key."
    if os.getenv(SECRET_KEYS[key], "").strip():
        return f"{SECRET_KEYS[key]} is set by an environment variable and cannot be removed here."
    current = read_settings_file(path)
    current.pop(key, None)
    write_settings_file(path, current)
    return None


def public_settings_view(path: Path) -> dict[str, Any]:
    """Browser-safe settings snapshot. Secrets are write-only (saved + last4 only)."""
    secrets_view: dict[str, dict[str, Any]] = {}
    for key in SECRET_KEYS:
        val, source = get_secret_with_source(path, key)
        secrets_view[key] = {
            "saved": bool(val),
            "last4": val[-4:] if len(val) >= 4 else ("*" * len(val) if val else ""),
            "source": source,
            "env_name": SECRET_KEYS[key],
            "read_only": source == "env",
        }

    values_view: dict[str, dict[str, Any]] = {}
    for key in NON_SECRET_DEFAULTS:
        val, source = get_setting_with_source(path, key)
        values_view[key] = {
            "value": val,
            "source": source,
            "env_name": NON_SECRET_DEFAULTS[key][0],
            "read_only": source == "env",
        }

    return {"secrets": secrets_view, "settings": values_view}


@dataclass(frozen=True)
class Settings:
    """Resolved filesystem paths and effective runtime configuration."""

    root_dir: Path
    data_dir: Path
    models_dir: Path
    logs_dir: Path
    web_dist_dir: Path
    settings_path: Path
    session_path: Path
    kokoro_model_path: Path
    kokoro_voices_path: Path
    tools_path: Path
    messages_path: Path
    schedule_path: Path
    instructions_path: Path
    history_path: Path
    call_log_path: Path
    host: str = "127.0.0.1"
    port: int = 8765
    voice: str = "af_heart"
    sample_rate: int = 16000
    vad_threshold: int = 400
    pause_seconds: float = 0.8
    turn_seconds: float = 2.0
    stt_lang: str = ""
    system_instructions: str = DEFAULT_SYSTEM_INSTRUCTIONS
    default_greeting: str = DEFAULT_GREETING

    @classmethod
    def from_env(cls, root_dir: Path | None = None) -> Settings:
        """Resolve effective settings from optional env overrides + data/settings.json."""
        root = (root_dir or ROOT_DIR).resolve()
        data_dir = Path(os.getenv("OPENCALL_DATA_DIR", str(root / "data")))
        models_dir = Path(os.getenv("OPENCALL_MODELS_DIR", str(root / "models")))
        logs_dir = Path(os.getenv("OPENCALL_LOGS_DIR", str(root / "logs")))
        session_name = os.getenv("OPENCALL_SESSION_NAME", "opencall")
        settings_path = data_dir / "settings.json"

        voice, _ = get_setting_with_source(settings_path, "voice")
        stt_lang, _ = get_setting_with_source(settings_path, "stt_lang")
        vad_threshold, _ = get_setting_with_source(settings_path, "vad_threshold")
        pause_seconds, _ = get_setting_with_source(settings_path, "pause_seconds")
        turn_seconds, _ = get_setting_with_source(settings_path, "turn_seconds")
        system_instructions, _ = get_setting_with_source(settings_path, "system_instructions")
        default_greeting, _ = get_setting_with_source(settings_path, "default_greeting")

        return cls(
            root_dir=root,
            data_dir=data_dir,
            models_dir=models_dir,
            logs_dir=logs_dir,
            web_dist_dir=root / "web" / "dist",
            settings_path=settings_path,
            session_path=data_dir / f"{session_name}.session",
            kokoro_model_path=models_dir / os.getenv("KOKORO_MODEL_FILE", "kokoro-v1.0.int8.onnx"),
            kokoro_voices_path=models_dir / os.getenv("KOKORO_VOICES_FILE", "voices-v1.0.bin"),
            tools_path=data_dir / "tools.json",
            messages_path=data_dir / "messages.txt",
            schedule_path=data_dir / "schedule.txt",
            instructions_path=data_dir / "instructions.txt",
            history_path=data_dir / "history.jsonl",
            call_log_path=logs_dir / "calls.log",
            host="127.0.0.1",  # Always bind loopback only.
            port=int(os.getenv("OPENCALL_PORT", "8765")),
            voice=str(voice),
            vad_threshold=int(vad_threshold),
            pause_seconds=float(pause_seconds),
            turn_seconds=float(turn_seconds),
            stt_lang=str(stt_lang),
            system_instructions=str(system_instructions),
            default_greeting=str(default_greeting),
        )

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.models_dir.mkdir(parents=True, exist_ok=True)
        self.logs_dir.mkdir(parents=True, exist_ok=True)


def known_env_secrets(settings_path: Path | None = None) -> tuple[str, ...]:
    """Return active secret strings from env and settings.json so logs mask them."""
    found: list[str] = []
    for key, env_name in SECRET_KEYS.items():
        if key == "tg_api_id":
            continue  # Numeric ID; keep short numbers from mangling timestamps.
        val = os.getenv(env_name, "").strip()
        if val:
            found.append(val)
        if settings_path is not None:
            file_val = str(read_settings_file(settings_path).get(key, "")).strip()
            if file_val and file_val not in found:
                found.append(file_val)
    return tuple(found)
