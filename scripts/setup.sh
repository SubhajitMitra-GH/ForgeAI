#!/usr/bin/env bash
# One-time setup for ForgeAI on a new machine (macOS or Linux).
# Needs: Python 3.12, Ollama >= 0.40 (older versions cannot run qwen3.5), ~13 GB free disk.
set -euo pipefail
cd "$(dirname "$0")/.."

say() { printf '\n==> %s\n' "$*"; }

say "Checking Python 3.12"
PY=$(command -v python3.12 || true)
if [ -z "$PY" ]; then
  echo "python3.12 not found. Install it (macOS: brew install python@3.12) and re-run." >&2
  exit 1
fi

say "Checking Ollama"
if ! command -v ollama >/dev/null; then
  echo "Ollama not found. Install it from https://ollama.com/download (macOS: brew install ollama)." >&2
  exit 1
fi
VER=$(ollama --version 2>/dev/null | grep -oE '[0-9]+\.[0-9]+' | tail -1)
MAJOR=${VER%%.*}; MINOR=${VER#*.}
if [ "${MAJOR:-0}" -eq 0 ] && [ "${MINOR:-0}" -lt 40 ]; then
  echo "Ollama $VER is too old for qwen3.5 (needs 0.40+). Update it (brew upgrade ollama)." >&2
  exit 1
fi
if ! ollama list >/dev/null 2>&1; then
  echo "Ollama is installed but not running. Start it in another terminal: ollama serve" >&2
  exit 1
fi

say "Downloading models (~12 GB the first time)"
ollama pull qwen3.5:9b        # factory + judge
ollama pull qwen3.5:4b        # the generated agents
ollama pull nomic-embed-text  # search

say "Creating .venv and installing Python packages"
"$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

say "Running the tests (no model needed, ~2 s)"
.venv/bin/pytest -q

say "Ready. Try:  .venv/bin/python -m forgeai run --brief demos/port-call/brief.txt --docs demos/port-call/docs --auto --quick"
