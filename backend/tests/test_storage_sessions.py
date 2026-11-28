"""Saving and loading one session. Every test uses a temporary folder, never the real data/."""

import json
import logging
import os
import stat
import sys
from pathlib import Path

import pytest
from factories import PRIVATE_TEXT, make_session

from app.models import Session, SessionState
from app.storage import (
    InvalidSessionId,
    SessionNotFound,
    SessionStore,
    SessionUnreadable,
    StorageError,
)
from app.storage import sessions as sessions_module

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="POSIX permissions")


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def store(data_dir: Path) -> SessionStore:
    return SessionStore(data_dir)


def session_file(data_dir: Path, session: Session) -> Path:
    return data_dir / "sessions" / f"{session.id}.json"


# --- save and load -------------------------------------------------------------


def test_store_creates_nothing_until_first_save(data_dir: Path, store: SessionStore) -> None:
    assert not data_dir.exists()
    store.save(make_session())
    assert (data_dir / "sessions").is_dir()


def test_save_then_load_gives_the_same_session(data_dir: Path, store: SessionStore) -> None:
    session = make_session()
    store.save(session)
    assert session_file(data_dir, session).is_file()
    assert store.exists(session.id)
    assert store.load(session.id) == session


def test_saving_again_overwrites_and_updates_the_time(store: SessionStore) -> None:
    session = make_session()
    store.save(session)
    first_saved = session.updated_at

    session.state = SessionState.REPORT
    store.save(session)

    loaded = store.load(session.id)
    assert loaded.state is SessionState.REPORT
    assert loaded.updated_at >= first_saved


def test_no_temporary_files_are_left_behind(data_dir: Path, store: SessionStore) -> None:
    session = make_session()
    store.save(session)
    store.save(session)
    assert [p.name for p in (data_dir / "sessions").iterdir()] == [f"{session.id}.json"]


# --- errors --------------------------------------------------------------------


def test_missing_session_is_not_found(store: SessionStore) -> None:
    with pytest.raises(SessionNotFound):
        store.load("0123456789ab")
    assert not store.exists("0123456789ab")


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{not json", "broken JSON"),
        ('{"schema_version": 1, "id": "x"}', "problem"),
        (None, "saved in format 2"),  # filled in below
    ],
)
def test_unreadable_files_give_a_clear_error(
    data_dir: Path, store: SessionStore, content: str | None, message: str
) -> None:
    session = make_session()
    store.save(session)
    path = session_file(data_dir, session)
    if content is None:
        data = json.loads(path.read_text())
        data["schema_version"] = 2
        content = json.dumps(data)
    path.write_text(content)

    with pytest.raises(SessionUnreadable, match=message) as info:
        store.load(session.id)
    assert PRIVATE_TEXT not in str(info.value)


def test_file_that_is_not_text_is_unreadable(data_dir: Path, store: SessionStore) -> None:
    session = make_session()
    store.save(session)
    session_file(data_dir, session).write_bytes(b"\xff\xfe\x00broken")
    with pytest.raises(SessionUnreadable):
        store.load(session.id)


def test_file_with_another_sessions_id_is_unreadable(data_dir: Path, store: SessionStore) -> None:
    session = make_session()
    store.save(session)
    session_file(data_dir, session).rename(data_dir / "sessions" / "0123456789ab.json")
    with pytest.raises(SessionUnreadable, match="id doesn't match"):
        store.load("0123456789ab")


@pytest.mark.parametrize(
    "bad_id",
    ["../../etc/passwd", "..", "", "ABCDEF123456", "0123456789ab.json", "abc", "0123456789abc"],
)
def test_ids_that_could_escape_the_folder_are_rejected(store: SessionStore, bad_id: str) -> None:
    for action in (store.load, store.exists, store.delete):
        with pytest.raises(InvalidSessionId):
            action(bad_id)


def test_session_with_a_foreign_id_is_not_saved(data_dir: Path, store: SessionStore) -> None:
    session = make_session()
    session.id = "../outside"
    with pytest.raises(InvalidSessionId):
        store.save(session)
    assert not (data_dir.parent / "outside.json").exists()


def test_failed_write_keeps_the_previous_version(
    data_dir: Path, store: SessionStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = make_session()
    store.save(session)
    before = session_file(data_dir, session).read_text()

    def broken_replace(src: object, dst: object) -> None:
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(sessions_module.os, "replace", broken_replace)
    session.state = SessionState.REPORT
    with pytest.raises(StorageError, match="No space left"):
        store.save(session)

    assert session_file(data_dir, session).read_text() == before
    assert [p.name for p in (data_dir / "sessions").iterdir()] == [f"{session.id}.json"]


# --- privacy -------------------------------------------------------------------


@posix_only
def test_files_and_folders_are_private(data_dir: Path, store: SessionStore) -> None:
    session = make_session()
    store.save(session)
    mode = lambda p: stat.S_IMODE(os.stat(p).st_mode)  # noqa: E731
    assert mode(data_dir) == 0o700
    assert mode(data_dir / "sessions") == 0o700
    assert mode(session_file(data_dir, session)) == 0o600


def test_logs_never_contain_content(
    data_dir: Path, store: SessionStore, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="app.storage.sessions")
    session = make_session()
    store.save(session)
    session_file(data_dir, session).write_text("{not json")
    store.list_sessions()  # logs the skipped file
    assert caplog.records
    assert PRIVATE_TEXT not in caplog.text
    assert "python developer" not in caplog.text
