#!/usr/bin/env bash
# Start AI Mock Interviewer from the code on this computer (macOS and Linux).
# Set up the model on the app's Settings screen (or in .env).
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

echo "Installing Python packages (first time only takes a minute)..."
(cd backend && uv sync --quiet)

if [ ! -f frontend/dist/index.html ] || [ "${1:-}" = "--rebuild" ]; then
  echo "Building the screens..."
  (cd frontend && npm install --no-fund --no-audit --silent && npm run build --silent)
fi

echo "Checking the model..."
(cd backend && uv run python -m app.llm.check) || echo "No working model yet: set one up on the Settings screen once the app is open."

# The port the server will use: PORT from the environment, else from .env, else 8000.
APP_PORT="${PORT:-$(grep -E '^PORT=' .env 2>/dev/null | cut -d= -f2 | tr -d '[:space:]' || true)}"
echo
echo "Open http://127.0.0.1:${APP_PORT:-8000} in your browser. Press Ctrl+C to stop."
cd backend && exec uv run python -m app
