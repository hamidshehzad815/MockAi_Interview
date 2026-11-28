#!/usr/bin/env bash
# Start AI Mock Interviewer on this computer (macOS and Linux).
#   scripts/start.sh            install what's missing, build the screens once, start
#   scripts/start.sh --rebuild  rebuild the screens first (after pulling new code)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

need() {
  if ! command -v "$1" >/dev/null 2>&1; then
    echo "Missing: $1. $2" >&2
    exit 1
  fi
}
need uv "Install it from https://docs.astral.sh/uv/getting-started/installation/"
need npm "Install Node.js 20 or newer from https://nodejs.org"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example. Add your GEMINI_API_KEY there (or set up Ollama), then run this again."
  exit 0
fi

echo "Installing Python packages (first time only takes a minute)..."
(cd backend && uv sync --quiet)

if [ ! -f frontend/dist/index.html ] || [ "${1:-}" = "--rebuild" ]; then
  echo "Building the screens..."
  (cd frontend && npm install --no-fund --no-audit --silent && npm run build --silent)
fi

echo "Checking the model..."
(cd backend && uv run python -m app.llm.check) || echo "The model check failed (see above). The app will start, but interviews need a working model."

# The port the server will use: PORT from the environment, else from .env, else 8000.
APP_PORT="${PORT:-$(grep -E '^PORT=' .env | cut -d= -f2 | tr -d '[:space:]' || true)}"
echo
echo "Open http://127.0.0.1:${APP_PORT:-8000} in your browser. Press Ctrl+C to stop."
cd backend && exec uv run python -m app
