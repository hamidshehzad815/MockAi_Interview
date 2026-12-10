"""Local storage under the data folder. Nothing here ever leaves the computer."""

from app.core.config import Settings
from app.storage.errors import (
    InvalidSessionId,
    SessionNotFound,
    SessionUnreadable,
    StorageError,
)
from app.storage.sessions import SessionStore, SessionSummary, summarize

__all__ = [
    "InvalidSessionId",
    "SessionNotFound",
    "SessionStore",
    "SessionSummary",
    "SessionUnreadable",
    "StorageError",
    "get_session_store",
    "summarize",
]


def get_session_store(settings: Settings) -> SessionStore:
    return SessionStore(settings.data_dir)
