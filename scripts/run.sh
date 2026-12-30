#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "==> Checking local OpenCall server..."
if [ ! -f ".env" ]; then
  echo "No .env found. Creating one from .env.example (fill in your keys before placing a call)."
  cp .env.example .env
fi

# opencall.server parses .env safely without shell execution (via config.load_env).

PYTHON_BIN=".venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
  echo "Run ./scripts/setup.sh first to create .venv and build the web UI."
  exit 1
fi

exec "$PYTHON_BIN" -m opencall.server
