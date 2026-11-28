"""Phase 1 data models: shared types, setup, question, answer."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from factories import PRIVATE_TEXT, question_data
from pydantic import ValidationError

from app.models import (
    FEEDBACK_ONLY_DIMENSIONS,
    NEVER_SCORED_DIMENSIONS,
    SCORED_DIMENSIONS,
    Answer,
    AnswerMetadata,
    Band,
    Dimension,
    InputMethod,
    InterviewSetup,
    KeyPoint,
    Level,
    Question,
    Rubric,
    new_id,
)

# --- shared types --------------------------------------------------------------


def test_dimension_groups_cover_all_eight_without_overlap() -> None:
    groups = [SCORED_DIMENSIONS, FEEDBACK_ONLY_DIMENSIONS, NEVER_SCORED_DIMENSIONS]
    assert len(Dimension) == 8
    assert set().union(*groups) == set(Dimension)
    assert sum(len(g) for g in groups) == 8
    assert Dimension.CONFIDENCE in FEEDBACK_ONLY_DIMENSIONS
    assert Dimension.INTEGRITY in NEVER_SCORED_DIMENSIONS


@pytest.mark.parametrize(
    ("score", "band", "label"),
    [
        (1, Band.WEAK, "Weak"),
        (2, Band.NEEDS_WORK, "Needs work"),
        (3, Band.SOLID, "Solid"),
        (4, Band.STRONG, "Strong"),
        (5, Band.EXCELLENT, "Excellent"),
    ],
)
def test_band_from_score(score: int, band: Band, label: str) -> None:
    assert Band.from_score(score) is band
    assert band.label == label


@pytest.mark.parametrize("score", [0, 6, -1])
def test_band_rejects_out_of_range_scores(score: int) -> None:
    with pytest.raises(ValueError):
        Band.from_score(score)


def test_new_ids_are_short_and_unique() -> None:
    ids = {new_id() for _ in range(1000)}
    assert len(ids) == 1000
    assert all(len(i) == 12 for i in ids)


# --- InterviewSetup ------------------------------------------------------------


def test_setup_minimal() -> None:
    setup = InterviewSetup(level="beginner", topic="  backend developer ")
    assert setup.level is Level.BEGINNER
    assert setup.topic == "backend developer"
    assert setup.resume_markdown is None


@pytest.mark.parametrize(
    "values",
    [
        {"level": "expert", "topic": "backend"},
        {"level": "beginner", "topic": "   "},
        {"level": "beginner", "topic": "x" * 201},
        {"level": "beginner", "topic": "backend", "colour": "blue"},  # unknown field
    ],
)
def test_setup_rejects_bad_values(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        InterviewSetup(**values)


def test_setup_blank_documents_become_none() -> None:
    setup = InterviewSetup(
        level="advanced", topic="pm", resume_markdown="  ", job_posting_markdown=""
    )
    assert setup.resume_markdown is None
    assert setup.job_posting_markdown is None


def test_setup_hides_documents_from_repr() -> None:
    setup = InterviewSetup(
        level="intermediate",
        topic="data analyst",
        resume_markdown=PRIVATE_TEXT,
        job_posting_markdown=PRIVATE_TEXT,
    )
    assert PRIVATE_TEXT not in repr(setup)
    assert PRIVATE_TEXT not in str(setup)
    assert "data analyst" in repr(setup)


# --- Question ------------------------------------------------------------------


def test_question_builds_with_defaults() -> None:
    data = question_data()
    del data["id"]
    q = Question(**data)
    assert len(q.id) == 12
    assert q.dimensions == [Dimension.KNOWLEDGE, Dimension.COMMUNICATION]
    assert q.key_points[0].core is True
    assert q.key_points[1].core is False
    assert q.key_point("kp2") is q.key_points[1]
    assert q.key_point("nope") is None
    assert q.created_at.tzinfo is not None


@pytest.mark.parametrize(
    "overrides",
    [
        {"difficulty": 0},
        {"difficulty": 7},
        {"text": ""},
        {"dimensions": []},
        {"dimensions": ["integrity"]},  # never scored
        {"dimensions": ["confidence"]},  # feedback only
        {"dimensions": ["knowledge", "knowledge"]},
        {"key_points": []},
        {"key_points": [{"id": "a", "text": "x"}, {"id": "a", "text": "y"}]},
        {"key_points": [{"text": "only optional", "core": False}]},
        {"rubric": {"weak": "w", "solid": "s"}},
    ],
)
def test_question_rejects_bad_values(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Question(**question_data(**overrides))


def test_question_is_rechecked_when_changed() -> None:
    q = Question(**question_data())
    with pytest.raises(ValidationError):
        q.difficulty = 9


def test_key_point_and_rubric_need_text() -> None:
    with pytest.raises(ValidationError):
        KeyPoint(text=" ")
    with pytest.raises(ValidationError):
        Rubric(weak="w", solid="", excellent="e")


def test_timestamps_need_a_time_zone_and_are_stored_in_utc() -> None:
    with pytest.raises(ValidationError):
        Question(**question_data(created_at=datetime(2026, 11, 28, 12, 0)))
    karachi = timezone(timedelta(hours=5))
    q = Question(**question_data(created_at=datetime(2026, 11, 28, 17, 0, tzinfo=karachi)))
    assert q.created_at == datetime(2026, 11, 28, 12, 0, tzinfo=UTC)
    assert q.created_at.utcoffset() == timedelta(0)


# --- Answer --------------------------------------------------------------------


def test_answer_defaults_to_text_input() -> None:
    a = Answer(text="  Lists can change, tuples cannot.  ")
    assert a.text == "Lists can change, tuples cannot."
    assert a.metadata.input_method is InputMethod.TEXT
    assert a.metadata.duration_seconds is None
    assert a.metadata.submitted_at.tzinfo is not None


def test_answer_with_metadata() -> None:
    a = Answer(text="x", metadata=AnswerMetadata(duration_seconds=42.5))
    assert a.metadata.duration_seconds == 42.5


@pytest.mark.parametrize(
    "values",
    [
        {"text": ""},
        {"text": "   "},
        {"text": "x", "metadata": {"duration_seconds": -1}},
        {"text": "x", "metadata": {"input_method": "telepathy"}},
    ],
)
def test_answer_rejects_bad_values(values: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Answer(**values)


def test_answer_text_never_shows_in_repr_or_errors() -> None:
    a = Answer(text=PRIVATE_TEXT)
    assert PRIVATE_TEXT not in repr(a)

    with pytest.raises(ValidationError) as info:
        Answer(text=PRIVATE_TEXT, metadata={"input_method": PRIVATE_TEXT})
    assert PRIVATE_TEXT not in str(info.value)


# --- JSON ----------------------------------------------------------------------


def test_models_round_trip_through_json() -> None:
    models = [
        InterviewSetup(level="beginner", topic="frontend", resume_markdown=PRIVATE_TEXT),
        Question(**question_data()),
        Answer(text="An answer", metadata=AnswerMetadata(duration_seconds=12)),
    ]
    for model in models:
        restored = type(model).model_validate_json(model.model_dump_json())
        assert restored == model


def test_rejected_change_is_undone() -> None:
    q = Question(**question_data())
    before = q.key_points
    with pytest.raises(ValidationError):
        q.key_points = [KeyPoint(text="optional only", core=False)]  # whole-model check fails
    assert q.key_points == before
    with pytest.raises(ValidationError):
        q.difficulty = 9  # field check fails
    assert q.difficulty == 2
