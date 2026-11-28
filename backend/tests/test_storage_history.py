"""History list, delete and past questions. Uses a temporary folder, never the real data/."""

from pathlib import Path

import pytest
from factories import make_session, make_thread, question_data

from app.core.config import Settings
from app.models import Question, Session
from app.storage import SessionNotFound, SessionStore, get_session_store


@pytest.fixture
def store(tmp_path: Path) -> SessionStore:
    return SessionStore(tmp_path / "data")


# --- list ----------------------------------------------------------------------


def test_empty_store_lists_nothing(store: SessionStore) -> None:
    assert store.list_sessions() == []
    assert store.past_questions("python developer", "beginner") == []


def test_list_shows_summaries_newest_first(store: SessionStore) -> None:
    old = make_session(topic="frontend developer", level="intermediate")
    new = make_session(topic="data analyst")
    store.save(old)
    store.save(new)

    summaries = store.list_sessions()
    assert [s.id for s in summaries] == [new.id, old.id]
    assert summaries[1].topic == "frontend developer"
    assert summaries[1].level == "intermediate"
    assert summaries[0].state == "question"


def test_one_broken_file_doesnt_break_the_list(tmp_path: Path, store: SessionStore) -> None:
    good = make_session()
    broken = make_session()
    store.save(good)
    store.save(broken)
    (tmp_path / "data" / "sessions" / f"{broken.id}.json").write_text("{not json")
    (tmp_path / "data" / "sessions" / "notes.json").write_text("{}")  # not one of ours

    assert [s.id for s in store.list_sessions()] == [good.id]


# --- delete --------------------------------------------------------------------


def test_delete_removes_the_session(store: SessionStore) -> None:
    session = make_session()
    store.save(session)
    store.delete(session.id)
    assert not store.exists(session.id)
    assert store.list_sessions() == []
    with pytest.raises(SessionNotFound):
        store.delete(session.id)


# --- past questions ------------------------------------------------------------


def session_asking(
    *texts: str, topic: str = "Python Developer", level: str = "beginner"
) -> Session:
    session = make_session(topic=topic, level=level)
    session.scores = []  # scores first: they refer to the threads
    session.threads = []
    for n, text in enumerate(texts):
        question = Question(**question_data(id=f"q{n}x", text=text))
        session.plan.add_question(question)
        thread = make_thread(follow_ups=0)
        thread.id = f"t{n}x"
        thread.question = question
        session.add_thread(thread)
    return session


def test_past_questions_match_topic_and_level(store: SessionStore) -> None:
    store.save(session_asking("What is a list?", "What is a dict?"))
    store.save(session_asking("What is a decorator?"))
    store.save(session_asking("What is a closure?", level="advanced"))
    store.save(session_asking("What is React?", topic="frontend developer"))

    questions = store.past_questions("  python developer ", "beginner")
    assert questions == ["What is a decorator?", "What is a list?", "What is a dict?"]


def test_past_questions_are_not_repeated(store: SessionStore) -> None:
    store.save(session_asking("What is a list?"))
    store.save(session_asking("What is a list?", "What is a set?"))
    assert store.past_questions("python developer", "beginner") == [
        "What is a list?",
        "What is a set?",
    ]


def test_deleted_sessions_no_longer_count(store: SessionStore) -> None:
    session = session_asking("What is a list?")
    store.save(session)
    store.delete(session.id)
    assert store.past_questions("python developer", "beginner") == []


def test_unknown_level_is_rejected(store: SessionStore) -> None:
    with pytest.raises(ValueError):
        store.past_questions("python developer", "expert")


# --- wiring --------------------------------------------------------------------


def test_get_session_store_uses_the_configured_data_folder(tmp_path: Path) -> None:
    store = get_session_store(Settings(_env_file=None, data_dir=tmp_path / "mydata"))
    session = make_session()
    store.save(session)
    assert (tmp_path / "mydata" / "sessions" / f"{session.id}.json").is_file()
