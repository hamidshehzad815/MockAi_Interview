"""Interview sessions saved as one JSON file each: `<data_dir>/sessions/<id>.json`.

- Saves are crash-safe: write a temporary file, flush it to disk, then rename it over
  the old file in one step. A crash mid-save leaves the previous version intact.
- Folders are 0700 and files 0600, so other accounts on the computer can't read them.
- Session ids are checked before they become file names, so they can't point outside.
- Only ids and operations are logged, never content.
"""

import logging
import os
import re
import tempfile
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from app.models import Level, Session, SessionState
from app.models.common import AppModel
from app.storage.errors import (
    InvalidSessionId,
    SessionNotFound,
    SessionUnreadable,
    StorageError,
)

logger = logging.getLogger(__name__)

SESSION_ID = re.compile(r"^[0-9a-f]{12}$")  # matches app.models.new_id()
DIR_MODE = 0o700
FILE_MODE = 0o600


class SessionSummary(AppModel):
    """What the history list shows, without the whole session."""

    id: str
    topic: str
    level: Level
    state: SessionState
    created_at: datetime
    updated_at: datetime


class SessionStore:
    def __init__(self, data_dir: Path) -> None:
        # Nothing is created until the first save.
        self._data_dir = data_dir
        self._dir = data_dir / "sessions"

    # --- one session -----------------------------------------------------------

    def save(self, session: Session) -> None:
        """Save (or overwrite) a session. Updates its `updated_at`."""
        path = self._path(session.id)
        session.touch()
        payload = session.model_dump_json(indent=2)
        try:
            self._ensure_dirs()
            self._write_atomic(path, payload)
        except OSError as exc:
            logger.warning("save failed session=%s error=%s", session.id, exc.strerror)
            raise StorageError(
                f"Could not save session {session.id} ({exc.strerror or 'disk problem'})"
            ) from None
        logger.debug("saved session=%s", session.id)

    def load(self, session_id: str) -> Session:
        path = self._path(session_id)
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise SessionNotFound(f"Session {session_id} was not found") from None
        except UnicodeDecodeError:
            raise SessionUnreadable(f"Session {session_id} could not be read (not text)") from None
        except OSError as exc:
            raise StorageError(
                f"Could not read session {session_id} ({exc.strerror or 'disk problem'})"
            ) from None

        try:
            session = Session.model_validate_json(raw)
        except ValidationError as exc:
            raise SessionUnreadable(
                f"Session {session_id} could not be read ({_describe(exc)})"
            ) from None
        if session.id != session_id:
            raise SessionUnreadable(f"Session {session_id} could not be read (id doesn't match)")
        return session

    def exists(self, session_id: str) -> bool:
        return self._path(session_id).is_file()

    def delete(self, session_id: str) -> None:
        """Remove a session for good (there is no trash folder)."""
        try:
            self._path(session_id).unlink()
        except FileNotFoundError:
            raise SessionNotFound(f"Session {session_id} was not found") from None
        except OSError as exc:
            raise StorageError(
                f"Could not delete session {session_id} ({exc.strerror or 'disk problem'})"
            ) from None
        logger.debug("deleted session=%s", session_id)

    # --- many sessions -----------------------------------------------------------

    def list_sessions(self) -> list[SessionSummary]:
        """All readable sessions, newest first. Broken files are skipped (and logged by id)."""
        summaries = [
            SessionSummary(
                id=s.id,
                topic=s.setup.topic,
                level=s.setup.level,
                state=s.state,
                created_at=s.created_at,
                updated_at=s.updated_at,
            )
            for s in self._load_all()
        ]
        return sorted(summaries, key=lambda s: s.updated_at, reverse=True)

    def past_questions(self, topic: str, level: Level | str) -> list[str]:
        """Questions already asked on this topic (any capitalisation) and level, newest first.

        For the planner, to avoid asking the same thing again.
        """
        wanted_topic = topic.strip().casefold()
        wanted_level = Level(level)
        sessions = [
            s
            for s in self._load_all()
            if s.setup.topic.casefold() == wanted_topic and s.setup.level is wanted_level
        ]
        sessions.sort(key=lambda s: s.updated_at, reverse=True)
        seen: dict[str, None] = {}  # keeps order, drops repeats
        for session in sessions:
            for thread in session.threads:
                seen.setdefault(thread.question.text, None)
        return list(seen)

    # --- helpers -------------------------------------------------------------------

    def _path(self, session_id: str) -> Path:
        if not isinstance(session_id, str) or not SESSION_ID.fullmatch(session_id):
            raise InvalidSessionId("That is not a valid session id")
        return self._dir / f"{session_id}.json"

    def _ids_on_disk(self) -> list[str]:
        if not self._dir.is_dir():
            return []
        return [p.stem for p in self._dir.glob("*.json") if SESSION_ID.fullmatch(p.stem)]

    def _load_all(self) -> list[Session]:
        sessions = []
        for session_id in self._ids_on_disk():
            try:
                sessions.append(self.load(session_id))
            except StorageError as exc:
                logger.warning("skipped session=%s reason=%s", session_id, type(exc).__name__)
        return sessions

    def _ensure_dirs(self) -> None:
        for folder in (self._data_dir, self._dir):
            folder.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
            with suppress(OSError):  # e.g. Windows, where the profile folder is private anyway
                os.chmod(folder, DIR_MODE)

    def _write_atomic(self, path: Path, payload: str) -> None:
        # mkstemp creates the file with 0600 permissions, in the same folder (same disk).
        fd, tmp_name = tempfile.mkstemp(dir=self._dir, prefix=f".{path.stem}.", suffix=".tmp")
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                file.write(payload)
                file.flush()
                os.fsync(file.fileno())
            os.replace(tmp, path)
        except BaseException:
            with suppress(OSError):
                tmp.unlink()
            raise
        with suppress(OSError):
            os.chmod(path, FILE_MODE)
        _fsync_dir(self._dir)


def _fsync_dir(folder: Path) -> None:
    """Make the rename itself survive a power cut (POSIX only; skipped elsewhere)."""
    with suppress(OSError, AttributeError):
        fd = os.open(folder, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def _describe(exc: ValidationError) -> str:
    """A short, content-free reason for a file that failed to load."""
    errors = exc.errors()
    if any(e["type"] == "json_invalid" for e in errors):
        return "broken JSON"
    for error in errors:
        if error["loc"] == ("schema_version",):
            return error["msg"].removeprefix("Value error, ")
    return f"{len(errors)} problem(s) with its contents"
