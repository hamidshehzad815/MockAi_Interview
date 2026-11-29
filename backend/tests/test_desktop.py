"""The desktop launcher's helpers (no window is opened)."""

import os
import socket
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
