#!/usr/bin/env bash
# Build the desktop app for this computer's system into backend/dist/.
#   macOS:   "Mock Interviewer.app" and a .dmg
#   Windows: a "Mock Interviewer" folder and a .zip (run from Git Bash)
#   Linux:   a "Mock Interviewer" folder and a .tar.gz
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="Mock Interviewer"
VERSION="${VERSION:-0.1.0}"
VERSION="${VERSION#v}"  # a tag like v0.1.0 gives 0.1.0

echo "Building the screens..."
(cd "$ROOT/frontend" && npm ci --no-fund --no-audit && npm run build)

echo "Building the app..."
cd "$ROOT/backend"
uv sync --extra desktop
uv run --extra desktop pyinstaller --noconfirm --clean packaging/mock_interviewer.spec

cd dist
case "$(uname -s)" in
  Darwin)
    ARCH="$(uname -m)"
    OUT="MockInterviewer-${VERSION}-macos-${ARCH}.dmg"
    rm -rf dmg "$OUT" && mkdir dmg
    cp -R "$NAME.app" dmg/
    ln -s /Applications dmg/Applications
    hdiutil create -quiet -volname "$NAME" -srcfolder dmg -ov -format UDZO "$OUT"
    rm -rf dmg
    ;;
  MINGW* | MSYS* | CYGWIN*)
    OUT="MockInterviewer-${VERSION}-windows-x64.zip"
    powershell -NoProfile -Command "Compress-Archive -Path '$NAME' -DestinationPath '$OUT' -Force"
    ;;
  *)
    OUT="MockInterviewer-${VERSION}-linux-$(uname -m).tar.gz"
    tar -czf "$OUT" "$NAME"
    ;;
esac
echo "Done: backend/dist/$OUT"
