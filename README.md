# OpenCall

A local-first AI voice assistant that places Telegram calls, holds two-way conversations with tool calling, and runs from a clean local web dashboard.

![OpenCall Landing](docs/screenshots/landing-desktop.png)

## Architecture

```mermaid
flowchart LR
    UI["Local Web App\n(React + TypeScript + Vite)"]
    SRV["aiohttp Server\n(127.0.0.1:8765)"]
    MGR["CallManager\n(1 active call)"]
    WRK["call_worker\n(Telethon + PyTgCalls)"]
    STT["Groq Whisper\n(whisper-large-v3)"]
    LLM["Groq GPT-OSS\n(openai/gpt-oss-20b)"]
    TTS["Kokoro ONNX\n(int8 CPU)"]
    TLS["Tools & Plugins\n(ThreadPoolExecutor)"]

    UI <-->|REST + SSE| SRV
    SRV --> MGR
    MGR <-->|stdin + JSON events| WRK
    WRK -->|incoming PCM| STT
    STT -->|transcript| LLM
    LLM <-->|non-blocking| TLS
    LLM -->|reply text| TTS
    TTS -->|WAV audio| WRK
```

- **No database server, no Docker required** — history, messages, schedule, and tool configs live in plain files under `data/`.
- **Single-call safety** — only one manually started outgoing call at a time.
- **Mandatory disclosure** — every call opens by stating it is an AI assistant and that the call is transcribed, even when you supply a custom greeting.

## Quick start (two commands)

**Requirements:** Python 3.12+, Node.js 20+, FFmpeg, a Telegram user account (phone number; bot accounts cannot make calls), and a Groq API key.

```bash
# 1. Install dependencies, download & verify Kokoro int8 models, and build the UI
./scripts/setup.sh

# 2. Add TG_API_ID, TG_API_HASH, and GROQ_API_KEY to .env, log in once, then run
.venv/bin/python scripts/login.py
./scripts/run.sh
```

Open `http://127.0.0.1:8765` in your browser:
- **`/`** — Landing page (what it is, how it works, features, privacy, setup).
- **`/app`** — Console with a grouped sidebar: **Calls** (New call, Live call, History), **Assistant** (Instructions, Tools, Schedule), **Inbox** (Messages), and **System** (Setup, Settings). See [docs/design.md](docs/design.md) for the light/dark design tokens.

![OpenCall Call Console](docs/screenshots/call-desktop.png)

## Configuration

Copy `.env.example` to `.env` (done automatically by `setup.sh` / `run.sh`).

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `TG_API_ID` | Yes | — | From [my.telegram.org](https://my.telegram.org) (user account, not a bot) |
| `TG_API_HASH` | Yes | — | From [my.telegram.org](https://my.telegram.org) |
| `GROQ_API_KEY` | Yes | — | From [console.groq.com/keys](https://console.groq.com/keys) |
| `OPENCALL_PORT` | No | `8765` | Local port (server always binds `127.0.0.1`) |
| `OPENCALL_VOICE` | No | `af_heart` | Kokoro voice name |
| `OPENCALL_STT_LANG` | No | `""` | Optional ISO language code for Whisper |
| `OPENCALL_VAD_THRESHOLD` | No | `400` | Incoming RMS noise gate |
| `OPENCALL_PAUSE_SECONDS` | No | `0.8` | Silence that ends a sentence |
| `OPENCALL_TURN_SECONDS` | No | `2.0` | Quiet window before the AI replies |
| `OPENCALL_SYSTEM_INSTRUCTIONS` | No | friendly assistant | Base instructions (never named `PROMPT`, because zsh reserves it) |

## Custom tools & plugins

### From the UI (`Tools` tab)
Add or delete custom tools without editing Python:
- **Fixed answer** — returns a static reply.
- **Save details** — appends caller details to your local Messages inbox.
- **Read web page / Call API** — HTTPS only, fixed host (no `{...}` placeholders in the domain), blocks loopback/private IPs, disables redirects whenever an API key is supplied, and runs off the audio event loop.

### From Python (`opencall/plugins/`)
Every public function (not starting with `_`) inside `opencall/plugins/*.py` is registered automatically on the next call. The function name is the tool name, the docstring tells the model when to use it, and string arguments are supplied by the model. See [opencall/plugins/news.py](opencall/plugins/news.py) for the built-in Google News RSS tool.

> Never pass caller-influenced tool arguments to a shell, `eval`, or arbitrary file path.

## Security & responsible use

- Server binds strictly to `127.0.0.1`, verifies the `Host` header, and blocks cross-site state changes with `X-OpenCall-UI`, `Origin`, and `Sec-Fetch-Site` checks.
- Secrets live only in `.env`, are never returned to the browser, and are redacted from logs, transcripts, messages, and typed "say this" input.
- Only call people who expect or consent to an AI voice call. OpenCall enforces one manual call at a time with no bulk or automated dialing.
- Check local call-recording and AI-disclosure laws before placing calls.

## Troubleshooting

- **`BotMethodInvalidError`**: You signed in with a bot token. Delete `data/opencall.session` and run `.venv/bin/python scripts/login.py` using a user phone number.
- **Missing Kokoro model**: Re-run `./scripts/setup.sh` to download and verify `kokoro-v1.0.int8.onnx` and `voices-v1.0.bin`.
- **FFmpeg not found**: Install via `brew install ffmpeg` (macOS) or `sudo apt install ffmpeg` (Linux).
- **Clean shutdown**: Press `Ctrl+C`. `call_worker` handles `SIGINT`/`SIGTERM` via an async event, calls `leave_call()` once, and cancels background tasks before disconnecting.
- **Groq `tool_choice` 400**: OpenCall sets `tool_choice: "auto"` when tools are enabled, omits tool fields when none are active, and retries once without tools if that 400 occurs.

## Testing & CI

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/ruff check opencall tests
.venv/bin/mypy opencall
npm --prefix web run typecheck && npm --prefix web run lint && npm --prefix web run build
```

All tests mock Telegram, `py-tgcalls`, Kokoro, and Groq.

## License

OpenCall's source code is licensed under the [MIT License](LICENSE).
Runtime dependencies `py-tgcalls` and `ntgcalls` are licensed under **LGPL-3.0-or-later** — see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for full details.
