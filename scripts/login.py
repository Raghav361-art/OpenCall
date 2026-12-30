#!/usr/bin/env python3
"""Interactive Telegram user login for OpenCall.

Uses your phone number and login code. Bot accounts cannot place Telegram voice calls.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from opencall.config import Settings, load_env  # noqa: E402


async def main() -> int:
    load_env(ROOT / ".env")
    settings = Settings.from_env(ROOT)
    settings.ensure_dirs()

    api_id = os.getenv("TG_API_ID", "").strip()
    api_hash = os.getenv("TG_API_HASH", "").strip()
    if not api_id or not api_hash:
        print("Set TG_API_ID and TG_API_HASH in .env first.", file=sys.stderr)
        return 1

    from telethon import TelegramClient

    session_stem = str(settings.session_path.with_suffix(""))
    client = TelegramClient(session_stem, int(api_id), api_hash)
    print("Signing in with a Telegram user account (phone number required; bots cannot call).")
    await client.start()
    me = await client.get_me()
    if getattr(me, "bot", False):
        await client.log_out()
        print("ERROR: Bot accounts cannot make Telegram calls. Use a user phone number.", file=sys.stderr)
        return 1
    settings.session_path.chmod(0o600)
    print(f"Login saved to {settings.session_path}")
    await client.disconnect()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
