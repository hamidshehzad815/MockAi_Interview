#!/usr/bin/env bash
# Build the desktop app for this computer's system into backend/dist/.
#   macOS:   "Mock Interviewer.app" and a .dmg
#   Windows: a "Mock Interviewer" folder and a .zip (run from Git Bash)
#   Linux:   a "Mock Interviewer" folder and a .tar.gz
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NAME="Mock Interviewer"
# The version comes from backend/app/__init__.py; a release tag (v0.1.1) must match it.
APP_VERSION="$(sed -nE 's/^__version__ = "([^"]+)"/\1/p' "$ROOT/backend/app/__init__.py")"
VERSION="${VERSION:-$APP_VERSION}"
VERSION="${VERSION#v}"
if [ "$VERSION" != "$APP_VERSION" ]; then
  echo "The tag says $VERSION but the app is version $APP_VERSION (backend/app/__init__.py)." >&2
  exit 1
fi
VERSION="$VERSION${VERSION_SUFFIX:-}"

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
