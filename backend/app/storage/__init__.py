"""Local storage under the data folder. Nothing here ever leaves the computer."""

from app.core.config import Settings
from app.storage.drills import DrillStore
from app.storage.errors import (
    DrillNotFound,
    InvalidId,
    InvalidSessionId,
    NotFound,
    SessionNotFound,
    SessionUnreadable,
    StorageError,
    Unreadable,
)
from app.storage.sessions import SessionStore, SessionSummary, summarize

__all__ = [
    "DrillNotFound",
    "DrillStore",
    "InvalidId",
    "InvalidSessionId",
    "NotFound",
    "SessionNotFound",
    "SessionStore",
    "SessionSummary",
    "SessionUnreadable",
    "StorageError",
    "Unreadable",
    "get_session_store",
    "summarize",
]


def get_session_store(settings: Settings) -> SessionStore:
    return SessionStore(settings.data_dir)
