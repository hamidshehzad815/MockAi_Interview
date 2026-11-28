"""Phase 2 data models: question threads, follow-ups and thread scores."""

from typing import Any

import pytest
from factories import PRIVATE_TEXT, make_thread, question_data, score_data
from pydantic import ValidationError

from app.models import (
    Answer,
    Band,
    DimensionScore,
    FollowUp,
    KeyPointStatus,
    Question,
    QuestionThread,
    ThreadScore,
)

# --- FollowUp ------------------------------------------------------------------


def test_missing_key_point_follow_up_must_name_the_point() -> None:
    with pytest.raises(ValidationError):
        FollowUp(text="What about dict keys?", reason="missing_key_point")
    FollowUp(text="Can you go deeper?", reason="depth")  # fine without a key point


def test_follow_up_rejects_unknown_reason() -> None:
    with pytest.raises(ValidationError):
        FollowUp(text="Random question", reason="random")


# --- QuestionThread ------------------------------------------------------------


def test_new_thread_waits_for_an_answer() -> None:
    thread = QuestionThread(question=Question(**question_data()))
    assert thread.answer is None
    assert thread.follow_ups == []
    assert thread.answers == []


def test_answers_are_listed_in_order() -> None:
    thread = make_thread(follow_ups=2)
    texts = [a.text for a in thread.answers]
    assert texts[0] == "Lists can change and tuples can't."
    assert texts[1].endswith("(0).") and texts[2].endswith("(1).")


def test_third_follow_up_is_rejected_and_not_added() -> None:
    thread = make_thread(follow_ups=2)
    with pytest.raises(ValidationError):
        thread.add_follow_up(FollowUp(text="One more?", reason="depth"))
    assert len(thread.follow_ups) == 2


def test_follow_up_needs_the_main_answer_first() -> None:
    thread = QuestionThread(question=Question(**question_data()))
    with pytest.raises(ValidationError):
        thread.add_follow_up(FollowUp(text="Go deeper?", reason="depth"))
    assert thread.follow_ups == []


def test_next_follow_up_needs_the_previous_one_answered() -> None:
    thread = make_thread(follow_ups=0)
    thread.add_follow_up(FollowUp(text="Go deeper?", reason="depth"))  # not answered yet
    with pytest.raises(ValidationError):
        thread.add_follow_up(FollowUp(text="And more?", reason="depth"))


def test_follow_up_must_refer_to_a_real_key_point() -> None:
    thread = make_thread(follow_ups=0)
    with pytest.raises(ValidationError):
        thread.add_follow_up(
            FollowUp(text="What about X?", reason="missing_key_point", key_point_id="nope")
        )


def test_thread_hides_answer_text_from_repr() -> None:
    thread = QuestionThread(question=Question(**question_data()), answer=Answer(text=PRIVATE_TEXT))
    assert PRIVATE_TEXT not in repr(thread)


# --- DimensionScore ------------------------------------------------------------


def dimension(**overrides: Any) -> dict[str, Any]:
    data = {"dimension": "knowledge", "score": 3, "evidence": ["a quote"], "reason": "ok"}
    data.update(overrides)
    return data


def test_dimension_score_has_a_band() -> None:
    assert DimensionScore(**dimension(score=2)).band is Band.NEEDS_WORK
    assert DimensionScore(**dimension(score=5)).band is Band.EXCELLENT


@pytest.mark.parametrize(
    "overrides",
    [
        {"score": 0},
        {"score": 6},
        {"evidence": []},  # evidence is required
        {"evidence": ["  "]},
        {"dimension": "confidence"},  # feedback only
        {"dimension": "integrity"},  # never scored
        {"dimension": "eye_contact"},  # not a dimension at all
    ],
)
def test_dimension_score_rejects_bad_values(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        DimensionScore(**dimension(**overrides))


def test_evidence_quotes_are_hidden_from_repr() -> None:
    score = DimensionScore(**dimension(evidence=[PRIVATE_TEXT]))
    assert PRIVATE_TEXT not in repr(score)


def test_band_is_not_saved_so_files_load_back() -> None:
    score = DimensionScore(**dimension())
    assert "band" not in score.model_dump()
    assert DimensionScore.model_validate_json(score.model_dump_json()) == score


# --- ThreadScore ---------------------------------------------------------------


def test_thread_score_builds_and_matches_its_thread() -> None:
    score = ThreadScore(**score_data())
    score.check_matches(make_thread(follow_ups=1))
    assert score.score_for("knowledge").score == 4
    assert score.score_for("communication") is None
    assert score.confidence_tips == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"dimension_scores": []},
        {"dimension_scores": [dimension(), dimension(score=4)]},  # knowledge twice
        {"key_points": []},
        {
            "key_points": [
                {"key_point_id": "kp1", "status": "missing"},
                {"key_point_id": "kp1", "status": "unprompted"},
            ]
        },
        {"key_points": [{"key_point_id": "kp1", "status": "half"}]},
        {"better_answer": ""},
    ],
)
def test_thread_score_rejects_bad_values(overrides: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ThreadScore(**score_data(**overrides))


@pytest.mark.parametrize(
    ("overrides", "follow_ups", "message"),
    [
        ({"thread_id": "other"}, 1, "different thread"),
        ({"question_id": "other"}, 1, "different thread"),
        ({"key_points": [{"key_point_id": "kp1", "status": "unprompted"}]}, 1, "each key point"),
        (
            {
                "key_points": [
                    {"key_point_id": "kp1", "status": "unprompted"},
                    {"key_point_id": "kp9", "status": "missing"},
                ]
            },
            1,
            "each key point",
        ),
        ({"dimension_scores": [dimension(dimension="behavioral")]}, 1, "doesn't test"),
        ({}, 0, "without follow-ups"),  # 'prompted' but no follow-up was asked
    ],
)
def test_thread_score_must_fit_its_thread(
    overrides: dict[str, Any], follow_ups: int, message: str
) -> None:
    score = ThreadScore(**score_data(**overrides))
    with pytest.raises(ValueError, match=message):
        score.check_matches(make_thread(follow_ups=follow_ups))


def test_key_point_status_values() -> None:
    assert {s.value for s in KeyPointStatus} == {"unprompted", "prompted", "missing"}


# --- JSON ----------------------------------------------------------------------


def test_thread_and_score_round_trip_through_json() -> None:
    thread = make_thread(follow_ups=2)
    score = ThreadScore(**score_data())
    assert QuestionThread.model_validate_json(thread.model_dump_json()) == thread
    assert ThreadScore.model_validate_json(score.model_dump_json()) == score
