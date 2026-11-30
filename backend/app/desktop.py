"""Run the app as a desktop program: `uv run --extra desktop python -m app.desktop`.

This is also what the installers start. It:
- keeps interviews and settings in the user's own app data folder
  (macOS: ~/Library/Application Support/AiMockInterviewer, Windows: %LOCALAPPDATA%),
- starts the server in the background on a free port, on this computer only,
- opens the app in its own window (pywebview), or in the browser if no window
  library is available, and stops the server when the window closes,
- writes technical logs (never answers or keys) to `desktop.log` in the data folder.
  A windowed app on Windows has no console at all (`sys.stdout` and `sys.stderr` are
  None), so anything that writes output must go to that file instead.
"""

import logging
import os
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path

import platformdirs

APP_NAME = "Mock Interviewer"
APP_FOLDER = "AiMockInterviewer"
HOST = "127.0.0.1"
START_TIMEOUT_S = 30.0
LOG_FILE = "desktop.log"
MAX_LOG_BYTES = 1_000_000  # then the old log is kept as desktop.log.1

logger = logging.getLogger(__name__)


def is_frozen() -> bool:
    """True inside a packaged app (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path | None:
    """Where a packaged app keeps its files (None when running from the code)."""
    root = getattr(sys, "_MEIPASS", None)
    return Path(root) if root else None


def user_data_dir() -> Path:
    return platformdirs.user_data_path(APP_FOLDER, appauthor=False)


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((HOST, 0))
        return int(sock.getsockname()[1])


def prepare_environment(port: int) -> None:
    """Settings for desktop use, set before the app reads its settings."""
    os.environ.setdefault("DATA_DIR", str(user_data_dir()))
    os.environ["HOST"] = HOST
    os.environ["PORT"] = str(port)
    root = bundle_root()
    if root is not None:
        os.environ.setdefault("MOCK_INTERVIEWER_FRONTEND", str(root / "frontend_dist"))


def setup_logging(data_dir: Path) -> Path:
    """Log to a file in the data folder, and give missing output streams somewhere to go."""
    data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)  # private, like the interviews
    path = data_dir / LOG_FILE
    if path.is_file() and path.stat().st_size > MAX_LOG_BYTES:
        path.replace(path.with_name(LOG_FILE + ".1"))
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    log = os.fdopen(fd, "a", encoding="utf-8", buffering=1)
    if sys.stdout is None:
        sys.stdout = log
    if sys.stderr is None:
        sys.stderr = log
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(log)],
        force=True,
    )
    return path


def server_config(app: object, port: int) -> object:
    """uvicorn settings. `log_config=None`: uvicorn's own log setup checks the console for
    colors, which crashes when there is no console; its logs go to our file instead."""
    import uvicorn

    return uvicorn.Config(app, host=HOST, port=port, log_level="warning", log_config=None)


def _wait_until_started(server: object, thread: threading.Thread) -> bool:
    deadline = time.monotonic() + START_TIMEOUT_S
    while time.monotonic() < deadline:
        if getattr(server, "started", False):
            return True
        if not thread.is_alive():
            return False
        time.sleep(0.05)
    return False


def main() -> int:
    port = free_port()
    prepare_environment(port)
    setup_logging(Path(os.environ["DATA_DIR"]))
    try:
        return _run(port)
    except Exception:
        logger.exception("the app stopped because of an unexpected error")
        raise


def _run(port: int) -> int:
    import uvicorn  # after the environment is ready: the app reads its settings on import

    from app.main import create_app

    server = uvicorn.Server(server_config(create_app(), port))
    thread = threading.Thread(target=server.run, name="server", daemon=True)
    thread.start()
    if not _wait_until_started(server, thread):
        logger.error("the app's server could not start")
        return 1

    url = f"http://{HOST}:{port}/"
    try:
        import webview
    except ImportError:
        webview = None

    try:
        if webview is not None:
            webview.create_window(APP_NAME, url, width=1180, height=860, min_size=(420, 600))
            webview.start()  # returns when the window is closed
        else:
            webbrowser.open(url)
            print(f"{APP_NAME} is running at {url}. Press Ctrl+C to stop.")
            while thread.is_alive():
                time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        server.should_exit = True
        thread.join(timeout=5)
    return 0


if __name__ == "__main__":
    sys.exit(main())
