"""Interview sessions, in `<data_dir>/sessions/` (see json_folder.py for how they're kept)."""

from datetime import datetime

from app.models import Level, Session, SessionState
from app.models.common import AppModel
from app.storage.errors import InvalidSessionId, SessionNotFound, SessionUnreadable
from app.storage.json_folder import JsonFolder


class SessionSummary(AppModel):
    """What the history list shows, without the whole session."""

    id: str
    topic: str
    level: Level
    state: SessionState
    created_at: datetime
    updated_at: datetime


def summarize(session: Session) -> SessionSummary:
    return SessionSummary(
        id=session.id,
        topic=session.setup.topic,
        level=session.setup.level,
        state=session.state,
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


class SessionStore(JsonFolder[Session]):
    model = Session
    folder = "sessions"
    noun = "session"
    invalid_id = InvalidSessionId
    not_found = SessionNotFound
    unreadable = SessionUnreadable

    def list_sessions(self) -> list[SessionSummary]:
        """All readable sessions, newest first. Broken files are skipped (and logged by id)."""
        return [summarize(s) for s in self.load_all()]

    def past_questions(self, topic: str, level: Level | str) -> list[str]:
        """Questions already asked on this topic (any capitalisation) and level, newest first.

        For the planner, to avoid asking the same thing again.
        """
        wanted_topic = topic.strip().casefold()
        wanted_level = Level(level)
        seen: dict[str, None] = {}  # keeps order, drops repeats
        for session in self.load_all():
            setup = session.setup
            if setup.topic.casefold() == wanted_topic and setup.level is wanted_level:
                for thread in session.threads:
                    seen.setdefault(thread.question.text, None)
        return list(seen)
