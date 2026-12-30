"""File-backed storage for call history, messages inbox, and schedule."""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .config import redact_secrets


@dataclass
class TranscriptEntry:
    time: str
    role: str  # "ai" | "caller" | "tool" | "system"
    text: str


@dataclass
class CallRecord:
    id: str
    target: str
    started_at: float
    ended_at: float | None
    duration_seconds: int
    status: str  # "completed" | "declined" | "busy" | "no_answer" | "failed" | "stopped"
    transcript: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def append_message(path: Path, text: str, *, source: str = "") -> bool:
    """Append a single message to the inbox file. Returns False if empty."""
    cleaned = " ".join(text.split())[:1000]
    if not cleaned:
        return False
    cleaned = redact_secrets(cleaned)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    prefix = f"[{source}] " if source else ""
    with path.open("a", encoding="utf-8") as handle:
        handle.write(f"{stamp}  {prefix}{cleaned}\n")
    return True


def read_messages(path: Path, *, limit: int = 200) -> list[dict[str, str]]:
    """Return messages newest-first as structured items."""
    if not path.is_file():
        return []
    items: list[dict[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if len(line) >= 16 and line[4] == "-" and line[7] == "-":
            items.append({"timestamp": line[:16], "text": redact_secrets(line[16:].strip())})
        else:
            items.append({"timestamp": "", "text": redact_secrets(line)})
    items.reverse()
    return items[:limit]


def read_schedule(path: Path) -> str:
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8")[:3000]


def write_schedule(path: Path, text: str) -> str:
    cleaned = text[:3000]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(cleaned, encoding="utf-8")
    return cleaned


def read_instructions(path: Path, fallback: str = "") -> str:
    if not path.is_file():
        return fallback
    text = path.read_text(encoding="utf-8").strip()[:2000]
    return text or fallback


def write_instructions(path: Path, text: str) -> str:
    cleaned = text.strip()[:2000]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(cleaned, encoding="utf-8")
    return cleaned


def append_call_record(path: Path, record: CallRecord) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record.to_dict(), ensure_ascii=False) + "\n")


def read_call_history(path: Path, *, limit: int = 100) -> list[dict[str, Any]]:
    """Return recorded calls newest-first."""
    if not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            item = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            records.append(item)
    records.reverse()
    return records[:limit]


def build_call_record(
    *,
    target: str,
    started_at: float,
    ended_at: float,
    status: str,
    transcript: list[TranscriptEntry],
) -> CallRecord:
    duration = max(0, int(round(ended_at - started_at)))
    return CallRecord(
        id=uuid.uuid4().hex[:12],
        target=target,
        started_at=started_at,
        ended_at=ended_at,
        duration_seconds=duration,
        status=status,
        transcript=[asdict(entry) for entry in transcript],
    )
