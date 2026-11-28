"""Phase 3 data models: interview plan and session."""

from datetime import timedelta
from typing import Any

import pytest
from factories import PRIVATE_TEXT, make_thread, plan_data, question_data, score_data
from pydantic import ValidationError

from app.models import (
    SCHEMA_VERSION,
    InterviewPlan,
    InterviewSetup,
    Question,
    Session,
    SessionState,
    ThreadScore,
)


def setup() -> InterviewSetup:
    return InterviewSetup(level="beginner", topic="python developer", resume_markdown=PRIVATE_TEXT)


def started_session() -> Session:
    return Session(setup=setup(), plan=InterviewPlan(**plan_data()), state="question")


# --- InterviewPlan -------------------------------------------------------------


def test_plan_builds_and_finds_questions() -> None:
    plan = InterviewPlan(**plan_data())
    assert [s.name for s in plan.sections] == ["warm-up", "core skills"]
    assert plan.question("q1") is plan.questions[0]
    assert plan.question("nope") is None


def test_plan_can_start_without_questions() -> None:
    assert InterviewPlan(**plan_data(questions=[])).questions == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"sections": []},
        {"sections": [plan_data()["sections"][0], plan_data()["sections"][0]]},  # same name
        {
            "sections": [
                {"name": "x", "dimensions": ["integrity"], "difficulty": 1, "question_count": 1}
            ]
        },
        {
            "sections": [
                {"name": "x", "dimensions": ["knowledge"], "difficulty": 1, "question_count": 0}
            ]
        },
        {"questions": [question_data(section="not in plan")]},
        {"questions": [question_data(), question_data()]},  # same id
    ],
)
def test_plan_rejects_bad_values(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        InterviewPlan(**plan_data(**overrides))


def test_add_question_is_checked() -> None:
    plan = InterviewPlan(**plan_data())
    plan.add_question(Question(**question_data(id="q2")))
    assert len(plan.questions) == 2
    with pytest.raises(ValidationError):
        plan.add_question(Question(**question_data(id="q3", section="unknown")))
    assert len(plan.questions) == 2


# --- Session -------------------------------------------------------------------


def test_new_session_is_preparing() -> None:
    session = Session(setup=setup())
    assert session.schema_version == SCHEMA_VERSION == 1
    assert session.state is SessionState.PREPARING
    assert session.plan is None
    assert session.threads == [] and session.scores == []
    assert len(session.id) == 12


def test_interview_cannot_start_without_a_plan() -> None:
    with pytest.raises(ValidationError, match="needs a plan"):
        Session(setup=setup(), state="warm_up")
    session = Session(setup=setup())
    with pytest.raises(ValidationError):
        session.add_thread(make_thread())


def test_threads_and_scores_are_added_with_checks() -> None:
    session = started_session()
    session.add_thread(make_thread(follow_ups=1))
    session.add_score(ThreadScore(**score_data()))
    assert session.thread("t1") is session.threads[0]
    assert session.score_for("t1").score_for("knowledge").score == 4

    with pytest.raises(ValidationError, match="only one score"):
        session.add_score(ThreadScore(**score_data()))
    with pytest.raises(ValidationError, match="thread ids must be unique"):
        session.add_thread(make_thread())
    assert len(session.threads) == 1 and len(session.scores) == 1


def test_thread_question_must_be_in_the_plan() -> None:
    session = Session(
        setup=setup(), plan=InterviewPlan(**plan_data(questions=[])), state="question"
    )
    with pytest.raises(ValidationError, match="isn't in the plan"):
        session.add_thread(make_thread())


def test_score_must_refer_to_a_thread_and_fit_it() -> None:
    session = started_session()
    with pytest.raises(ValidationError, match="isn't in the session"):
        session.add_score(ThreadScore(**score_data()))

    session.add_thread(make_thread(follow_ups=0))
    with pytest.raises(ValidationError, match="without follow-ups"):  # 'prompted' needs a follow-up
        session.add_score(ThreadScore(**score_data()))


def test_session_rejects_unknown_state_and_bad_times() -> None:
    with pytest.raises(ValidationError):
        Session(setup=setup(), state="lunch_break")
    session = Session(setup=setup())
    with pytest.raises(ValidationError):
        session.updated_at = session.created_at - timedelta(seconds=1)


def test_touch_moves_updated_at_forward() -> None:
    session = Session(setup=setup())
    before = session.updated_at
    session.touch()
    assert session.updated_at >= before


def test_file_from_another_format_version_is_rejected_clearly() -> None:
    data = Session(setup=setup()).model_dump(mode="json")
    data["schema_version"] = 2
    with pytest.raises(ValidationError, match="saved in format 2"):
        Session.model_validate(data)


def test_session_hides_private_text_from_repr() -> None:
    session = started_session()
    session.add_thread(make_thread())
    assert PRIVATE_TEXT not in repr(session)


# --- save format ---------------------------------------------------------------


def test_full_session_round_trips_through_json_unchanged() -> None:
    session = started_session()
    session.add_thread(make_thread(follow_ups=2))
    session.add_score(ThreadScore(**score_data()))
    session.state = SessionState.REPORT
    session.touch()

    saved = session.model_dump_json(indent=2)
    restored = Session.model_validate_json(saved)

    assert restored == session
    assert restored.model_dump_json(indent=2) == saved
    assert '"schema_version": 1' in saved
