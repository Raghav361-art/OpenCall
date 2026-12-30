# Changelog

All notable changes to OpenCall are documented here.

## 0.1.0 — 2026-12-30

### Added
- Refactored working prototype into the `opencall` Python package (`config`, `storage`, `setup_check`, `listener`, `groq_client`, `tools`, `plugins/news`, `call_worker`, `call_manager`, `server`).
- Local-first `aiohttp` server bound to `127.0.0.1` with Host verification, `X-OpenCall-UI` CSRF header, Origin/Sec-Fetch-Site checks, and SSE live event stream.
- React + TypeScript + Vite web app with Landing page (`/`) and Dashboard (`/app`) featuring the "night opencall" design and live SVG patch-cable schematic.
- Mandatory AI + transcription opening disclosure automatically prepended when missing from custom greetings.
- Secret redaction across logs, transcripts, messages, and typed "say this" input.
- HTTPS-only, fixed-host, SSRF-guarded custom page/API tools with `NoRedirect` when API keys are set.
- Graceful `SIGINT`/`SIGTERM` shutdown and guarded single `leave_call()` teardown in `call_worker`.
- One-command setup (`scripts/setup.sh`), run (`scripts/run.sh`), phone-number login (`scripts/login.py`), MIT license, `THIRD_PARTY_NOTICES.md`, mocked test suite, and GitHub Actions CI.
