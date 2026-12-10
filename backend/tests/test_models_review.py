"""Final review and report models."""

from typing import Any

import pytest
from factories import make_session
from pydantic import ValidationError

from app.models import (
    AreaEstimate,
    Band,
    Contradiction,
    DimensionResult,
    Evidence,
    FinalReview,
    RecurringGap,
    Session,
)


def review(**overrides: Any) -> FinalReview:
    data: dict[str, Any] = {
        "summary": "A good start. You knew the basics and explained them clearly.",
        "contradictions": [
            Contradiction(
                first_quote="Lists can change",
                first_thread_id="t1",
                second_quote="worked at Acme",
                note="Make sure your story matches your resume.",
            )
        ],
        "recurring_gaps": [RecurringGap(gap="No examples.", thread_ids=["t1"])],
        "area_levels": [
            AreaEstimate(area="Data types", level="beginner", thread_ids=["t1"], reason="Basics.")
        ],
        "top_three": ["Give an example."],
    }
    data.update(overrides)
    return FinalReview(**data)


def test_review_is_saved_in_the_session_and_round_trips() -> None:
    session = make_session()
    session.review = review()
    again = Session.model_validate_json(session.model_dump_json())
    assert again == session
    assert again.review.contradictions[0].from_resume
    assert again.review.thread_ids() == {"t1"}


def test_review_must_refer_to_threads_in_the_session() -> None:
    session = make_session()
    bad = review(recurring_gaps=[RecurringGap(gap="No examples.", thread_ids=["nope"])])
    with pytest.raises(ValidationError):
        session.review = bad
    assert session.review is None  # the old value is kept


def test_review_hides_quotes_from_repr() -> None:
    text = repr(review())
    assert "Lists can change" not in text
    assert "Acme" not in text


@pytest.mark.parametrize(
    "overrides",
    [
        {"summary": "  "},
        {"top_three": ["a", "b", "c", "d"]},
        {"area_levels": [{"area": "x", "level": "expert", "thread_ids": ["t1"], "reason": "r"}]},
        {"recurring_gaps": [{"gap": "x", "thread_ids": []}]},
    ],
)
def test_review_rejects_bad_values(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        review(**overrides)


def evidence(score: int = 3, band: str = "solid") -> Evidence:
    return Evidence(
        thread_id="t1", question="Q?", score=score, band=band, quotes=["A quote"], reason="R."
    )


def test_band_must_match_the_score() -> None:
    assert evidence(4, "strong").band is Band.STRONG
    with pytest.raises(ValidationError):
        evidence(4, "solid")


def test_dimension_result_needs_evidence_and_a_scored_dimension() -> None:
    data: dict[str, Any] = {
        "dimension": "knowledge",
        "label": "Topic knowledge",
        "score": 3,
        "band": "solid",
        "question_count": 2,
        "limited_evidence": False,
        "evidence": [evidence()],
    }
    assert DimensionResult(**data).band is Band.SOLID
    assert DimensionResult(**{**data, "score": 3.4}).band is Band.SOLID
    for bad in (
        {"evidence": []},
        {"dimension": "integrity"},
        {"question_count": 0},
        {"score": 3.5},  # that would be "strong"
        {"score": 5.1},
    ):
        with pytest.raises(ValidationError):
            DimensionResult(**{**data, **bad})
