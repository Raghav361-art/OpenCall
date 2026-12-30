# Contributing to OpenCall

Thank you for contributing!

## Local development

1. Run `./scripts/setup.sh` to create `.venv`, download Kokoro model files, and build `web/dist`.
2. Run backend checks:
   ```bash
   .venv/bin/python -m unittest discover -s tests -v
   .venv/bin/ruff check opencall tests
   .venv/bin/mypy opencall
   ```
3. Run frontend checks:
   ```bash
   npm --prefix web run typecheck
   npm --prefix web run lint
   npm --prefix web run build
   ```

## Guidelines

- Never commit `.env`, `*.session`, `tools.json`, call logs, messages, schedules, or model binaries.
- Tests must mock Telegram, `py-tgcalls`, Kokoro, and Groq — no real keys or real phone calls in CI.
- Custom tools must never expose shell execution, `eval`, or arbitrary filesystem access.
- Keep the mandatory AI + transcription disclosure intact on every outgoing call.
- Use clear, small commits and open a pull request with a short summary of what you tested.
