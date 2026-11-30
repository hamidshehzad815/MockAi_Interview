"""The desktop launcher's helpers (no window is opened)."""

import os
import socket
import sys
from pathlib import Path

import pytest

from app import desktop
from app.api.frontend import frontend_dir


def test_free_port_is_free() -> None:
    port = desktop.free_port()
    with socket.socket() as sock:
        sock.bind((desktop.HOST, port))  # would fail if taken


def test_environment_for_desktop_use(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("DATA_DIR", "HOST", "PORT", "MOCK_INTERVIEWER_FRONTEND"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(desktop, "user_data_dir", lambda: tmp_path / "AiMockInterviewer")
    monkeypatch.setattr(desktop, "bundle_root", lambda: tmp_path / "bundle")

    desktop.prepare_environment(54321)
    assert os.environ["DATA_DIR"] == str(tmp_path / "AiMockInterviewer")
    assert os.environ["HOST"] == "127.0.0.1" and os.environ["PORT"] == "54321"
    assert frontend_dir() == tmp_path / "bundle" / "frontend_dist"


def test_a_data_folder_set_by_the_user_is_kept(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "mine"))
    monkeypatch.setattr(desktop, "bundle_root", lambda: None)
    monkeypatch.delenv("MOCK_INTERVIEWER_FRONTEND", raising=False)
    desktop.prepare_environment(1234)
    assert os.environ["DATA_DIR"] == str(tmp_path / "mine")
    assert frontend_dir().name == "dist"  # the repo's frontend/dist when not packaged


def test_not_frozen_when_running_from_the_code() -> None:
    assert not desktop.is_frozen() and desktop.bundle_root() is None


def test_user_data_dir_is_per_user() -> None:
    assert desktop.user_data_dir().name == desktop.APP_FOLDER


def test_works_without_a_console(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A windowed app on Windows has no stdout/stderr (GitHub issue #1)."""
    import logging

    from fastapi import FastAPI

    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        path = desktop.setup_logging(tmp_path / "data")
        assert sys.stdout is not None and sys.stderr is not None
        config = desktop.server_config(FastAPI(), 8123)  # crashed before the fix
        config.load()
        logging.getLogger("uvicorn.error").warning("server note")
        print("stray output")  # must not crash either
        sys.stdout.flush()
        text = path.read_text()
        assert "server note" in text and "stray output" in text
        assert path.stat().st_mode & 0o777 == 0o600
        assert path.parent.stat().st_mode & 0o777 == 0o700
    finally:
        for handler in root.handlers:
            if handler not in saved_handlers:
                handler.close()
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
        if sys.stdout is not None and sys.stdout is not sys.__stdout__:
            sys.stdout.close()


def test_big_log_is_rotated(tmp_path: Path) -> None:
    import logging

    (tmp_path / desktop.LOG_FILE).write_text("x" * (desktop.MAX_LOG_BYTES + 1))
    root = logging.getLogger()
    saved_handlers, saved_level = root.handlers[:], root.level
    try:
        desktop.setup_logging(tmp_path)
        assert (tmp_path / (desktop.LOG_FILE + ".1")).stat().st_size > desktop.MAX_LOG_BYTES
        assert (tmp_path / desktop.LOG_FILE).stat().st_size == 0
    finally:
        for handler in root.handlers:
            if handler not in saved_handlers:
                handler.close()
        root.handlers[:] = saved_handlers
        root.setLevel(saved_level)
