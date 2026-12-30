#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3.12}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  PYTHON_BIN="python3"
fi

echo "==> Using $PYTHON_BIN ($($PYTHON_BIN --version))"
if [ ! -d ".venv" ]; then
  "$PYTHON_BIN" -m venv .venv
fi

echo "==> Installing Python dependencies..."
.venv/bin/python -m pip install --upgrade pip >/dev/null
.venv/bin/pip install -r requirements.txt

echo "==> Preparing directories..."
mkdir -p data models logs
if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example — fill in TG_API_ID, TG_API_HASH, and GROQ_API_KEY."
fi

MODEL_BASE="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
download_model() {
  local name="$1"
  local dest="models/$name"
  local min_bytes="$2"
  if [ -s "$dest" ] && [ "$(wc -c < "$dest" | tr -d ' ')" -ge "$min_bytes" ]; then
    echo "    $name already present and non-empty."
    return 0
  fi
  echo "==> Downloading $name..."
  curl -fL --retry 3 -o "$dest.part" "$MODEL_BASE/$name"
  local actual_bytes
  actual_bytes="$(wc -c < "$dest.part" | tr -d ' ')"
  if [ "$actual_bytes" -lt "$min_bytes" ]; then
    rm -f "$dest.part"
    echo "ERROR: Downloaded $name looks too small ($actual_bytes bytes)." >&2
    exit 1
  fi
  mv "$dest.part" "$dest"
  echo "    Verified $name ($actual_bytes bytes)."
}

download_model "kokoro-v1.0.int8.onnx" 50000000
download_model "voices-v1.0.bin" 20000000

echo "==> Building frontend..."
npm --prefix web ci
npm --prefix web run build

echo "==> Running setup check..."
.venv/bin/python -m opencall.setup_check || true
echo "==> Setup complete. Fill in .env, run '.venv/bin/python scripts/login.py', then run './scripts/run.sh'."
