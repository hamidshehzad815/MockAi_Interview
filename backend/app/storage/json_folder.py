"""Records saved as one JSON file each: `<data_dir>/<folder>/<id>.json`.

- Saves are crash-safe: write a temporary file, flush it to disk, then rename it over
  the old file in one step. A crash mid-save leaves the previous version intact.
- Folders are 0700 and files 0600, so other accounts on the computer can't read them.
- Ids are checked before they become file names, so they can't point outside.
- Only ids and operations are logged, never content.
"""

import logging
import os
import re
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import ClassVar, Generic, TypeVar

from pydantic import ValidationError

from app.models.common import AppModel
from app.storage.errors import InvalidId, NotFound, StorageError, Unreadable

logger = logging.getLogger(__name__)

RECORD_ID = re.compile(r"^[0-9a-f]{12}$")  # matches app.models.new_id()
DIR_MODE = 0o700
FILE_MODE = 0o600


R = TypeVar("R", bound=AppModel)  # with `id`, `updated_at` and `touch()`


class JsonFolder(Generic[R]):
    """Base for the stores; each one says what it keeps, and where."""

    model: ClassVar[type[AppModel]]
    folder: ClassVar[str]
    noun: ClassVar[str]  # for messages and logs, e.g. "session"
    invalid_id: ClassVar[type[InvalidId]] = InvalidId
    not_found: ClassVar[type[NotFound]] = NotFound
    unreadable: ClassVar[type[Unreadable]] = Unreadable

    def __init__(self, data_dir: Path) -> None:
        # Nothing is created until the first save.
        self._data_dir = data_dir
        self._dir = data_dir / self.folder

    # --- one record --------------------------------------------------------------

    def save(self, record: R) -> None:
        """Save (or overwrite) a record. Updates its `updated_at`."""
        path = self._path(record.id)
        record.touch()
        payload = record.model_dump_json(indent=2)
        try:
            self._ensure_dirs()
            self._write_atomic(path, payload)
        except OSError as exc:
            logger.warning("save failed %s=%s error=%s", self.noun, record.id, exc.strerror)
            raise StorageError(
                f"Could not save {self.noun} {record.id} ({exc.strerror or 'disk problem'})"
            ) from None
        logger.debug("saved %s=%s", self.noun, record.id)

    def load(self, record_id: str) -> R:
        path = self._path(record_id)
        name = f"{self.noun.capitalize()} {record_id}"
        try:
            raw = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise self.not_found(f"{name} was not found") from None
        except UnicodeDecodeError:
            raise self.unreadable(f"{name} could not be read (not text)") from None
        except OSError as exc:
            raise StorageError(
                f"Could not read {self.noun} {record_id} ({exc.strerror or 'disk problem'})"
            ) from None

        try:
            record = self.model.model_validate_json(raw)
        except ValidationError as exc:
            raise self.unreadable(f"{name} could not be read ({_describe(exc)})") from None
        if record.id != record_id:
            raise self.unreadable(f"{name} could not be read (id doesn't match)")
        return record

    def exists(self, record_id: str) -> bool:
        return self._path(record_id).is_file()

    def delete(self, record_id: str) -> None:
        """Remove a record for good (there is no trash folder)."""
        try:
            self._path(record_id).unlink()
        except FileNotFoundError:
            raise self.not_found(f"{self.noun.capitalize()} {record_id} was not found") from None
        except OSError as exc:
            raise StorageError(
                f"Could not delete {self.noun} {record_id} ({exc.strerror or 'disk problem'})"
            ) from None
        logger.debug("deleted %s=%s", self.noun, record_id)

    # --- all records ---------------------------------------------------------------

    def load_all(self) -> list[R]:
        """All readable records, newest first. Broken files are skipped (and logged by id)."""
        records = []
        for record_id in self._ids_on_disk():
            try:
                records.append(self.load(record_id))
            except StorageError as exc:
                logger.warning("skipped %s=%s reason=%s", self.noun, record_id, type(exc).__name__)
        return sorted(records, key=lambda r: r.updated_at, reverse=True)

    # --- helpers -------------------------------------------------------------------

    def _path(self, record_id: str) -> Path:
        if not isinstance(record_id, str) or not RECORD_ID.fullmatch(record_id):
            raise self.invalid_id(f"That is not a valid {self.noun} id")
        return self._dir / f"{record_id}.json"

    def _ids_on_disk(self) -> list[str]:
        if not self._dir.is_dir():
            return []
        return [p.stem for p in self._dir.glob("*.json") if RECORD_ID.fullmatch(p.stem)]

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
