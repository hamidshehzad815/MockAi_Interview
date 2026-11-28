"""Scoring one question thread (fake LLM, no network)."""

from typing import Any

import pytest
from factories import make_thread, question_data
from llm_script import ScriptedLLM

from app.llm import LLMUnavailable
from app.models import Answer, KeyPointStatus, Question, QuestionThread
from app.prompts import load_prompt
from app.scoring import ScoringError, score_thread
from app.scoring.scorer import DimensionDraft, KeyPointCheck, ScoreDraft, quote_in

pytestmark = pytest.mark.anyio

# make_thread(): q1 tests knowledge + communication; kp1 is core, kp2 is extra.
# Main answer: "Lists can change and tuples can't."
# Follow-up answers: "Yes, because it is immutable (0)." etc.


def draft(
    *,
    kp1: str = "unprompted",
    kp2: str = "prompted",
    knowledge: int = 5,
    communication: int = 4,
    evidence: list[str] | None = None,
    **overrides: Any,
) -> ScoreDraft:
    quotes = evidence if evidence is not None else ["Lists can change and tuples can't."]
    data: dict[str, Any] = {
        "key_points": [
            KeyPointCheck(key_point_id="kp1", status=kp1),
            KeyPointCheck(key_point_id="kp2", status=kp2),
        ],
        "dimensions": [
            DimensionDraft(
                dimension="knowledge", evidence=quotes, reason="Correct.", score=knowledge
            ),
            DimensionDraft(
                dimension="communication", evidence=quotes, reason="Clear.", score=communication
            ),
        ],
        "strengths": ["Answered first, then explained."],
        "gaps": ["No example."],
        "better_answer": "Lists are mutable; tuples are not, so tuples can be dict keys.",
    }
    data.update(overrides)
    return ScoreDraft(**data)


async def test_score_follows_the_draft_and_fits_the_thread() -> None:
    thread = make_thread(follow_ups=1)
    llm = ScriptedLLM(ScoreDraft=draft())
    score = await score_thread(thread, "beginner", llm)

    score.check_matches(thread)
    assert score.score_for("knowledge").score == 5
    assert score.score_for("communication").score == 4
    assert {k.key_point_id: k.status for k in score.key_points} == {
        "kp1": KeyPointStatus.UNPROMPTED,
        "kp2": KeyPointStatus.PROMPTED,
    }
    assert score.strengths == ["Answered first, then explained."]

    call = llm.calls[0]
    assert call.system == load_prompt("score_thread")
    assert call.temperature == 0.0
    assert "Candidate level: beginner" in call.prompt
    assert "- kp1: Lists are mutable, tuples are immutable (core)" in call.prompt
    assert "Interviewer (follow-up 1, about kp2):" in call.prompt
    assert "Candidate: Yes, because it is immutable (0)." in call.prompt
    assert "<transcript>" in call.prompt


# --- the cap at 4 --------------------------------------------------------------


@pytest.mark.parametrize("status", ["prompted", "missing"])
async def test_core_point_not_given_unprompted_caps_scores_at_4(status: str) -> None:
    thread = make_thread(follow_ups=1)
    score = await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=draft(kp1=status)))
    assert score.score_for("knowledge").score == 4
    assert score.score_for("communication").score == 4


async def test_extra_point_prompted_doesnt_cap() -> None:
    thread = make_thread(follow_ups=1)
    score = await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=draft(kp2="missing")))
    assert score.score_for("knowledge").score == 5


async def test_prompted_without_follow_ups_counts_as_unprompted() -> None:
    thread = make_thread(follow_ups=0)
    score = await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=draft(kp1="prompted")))
    assert score.key_points[0].status is KeyPointStatus.UNPROMPTED
    assert score.score_for("knowledge").score == 5  # not capped
    score.check_matches(thread)


async def test_key_points_the_model_skipped_or_garbled_are_missing() -> None:
    thread = make_thread(follow_ups=1)
    garbled = draft(key_points=[KeyPointCheck(key_point_id="kp1", status="sort of")])
    score = await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=garbled))
    assert [k.status for k in score.key_points] == [KeyPointStatus.MISSING] * 2
    assert score.score_for("knowledge").score == 4  # core point missing: capped


# --- evidence must be real -----------------------------------------------------


@pytest.mark.parametrize(
    ("quote", "found"),
    [
        ("Lists can change and tuples can't.", True),
        ("  “lists CAN change   and tuples”  ", True),
        ("Lists can change ... tuples can't", True),
        ("Yes, because it is immutable", True),  # from a follow-up answer
        ("Lists are faster than tuples", False),  # invented
        ("What is the difference", False),  # the interviewer's words, not the candidate's
        ("...", False),
        ("a", False),
    ],
)
def test_quote_check(quote: str, found: bool) -> None:
    thread = make_thread(follow_ups=1)
    answers = " ".join(a.text for a in thread.answers)
    assert quote_in(quote, answers) is found


async def test_invented_quotes_are_dropped() -> None:
    thread = make_thread(follow_ups=1)
    mixed = draft(evidence=["Lists can change and tuples can't.", "I love tuples so much"])
    score = await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=mixed))
    assert score.score_for("knowledge").evidence == ["Lists can change and tuples can't."]


async def test_dimension_without_real_evidence_is_dropped() -> None:
    thread = make_thread(follow_ups=1)
    d = draft()
    d.dimensions[1].evidence = ["This was never said"]
    score = await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=d))
    assert score.score_for("communication") is None
    assert score.score_for("knowledge") is not None


async def test_no_backed_score_at_all_is_an_error() -> None:
    thread = make_thread(follow_ups=1)
    with pytest.raises(ScoringError, match="quote"):
        await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=draft(evidence=["made up"])))


# --- only allowed dimensions ---------------------------------------------------


async def test_untested_and_unscored_dimensions_are_ignored() -> None:
    thread = make_thread(follow_ups=1)
    d = draft()
    quote = ["Lists can change and tuples can't."]
    d.dimensions += [
        DimensionDraft(dimension="behavioral", evidence=quote, reason="x", score=5),  # not tested
        DimensionDraft(dimension="integrity", evidence=quote, reason="x", score=1),  # never scored
        DimensionDraft(
            dimension="confidence", evidence=quote, reason="x", score=2
        ),  # feedback only
        DimensionDraft(dimension="knowledge", evidence=quote, reason="dup", score=1),  # repeat
        DimensionDraft(dimension="eye_contact", evidence=quote, reason="x", score=3),
    ]
    d.dimensions[1].score = 9  # out of range: dropped
    score = await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=d))
    assert [s.dimension for s in score.dimension_scores] == ["knowledge"]
    assert score.score_for("knowledge").score == 5


# --- several runs: median --------------------------------------------------------


async def test_several_runs_take_the_median() -> None:
    thread = make_thread(follow_ups=1)
    llm = ScriptedLLM(
        ScoreDraft=[
            draft(knowledge=2, communication=3, kp2="missing"),
            draft(knowledge=5, communication=3),
            draft(knowledge=3, communication=4, kp2="missing"),
        ]
    )
    score = await score_thread(thread, "beginner", llm, runs=3)
    assert len(llm.calls) == 3
    assert score.score_for("knowledge").score == 3
    assert score.score_for("communication").score == 3
    assert score.key_points[1].status is KeyPointStatus.MISSING  # 2 of 3 votes


# --- other cases -----------------------------------------------------------------


async def test_missing_better_answer_falls_back_to_the_rubric() -> None:
    thread = make_thread(follow_ups=1)
    score = await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=draft(better_answer=" ")))
    assert score.better_answer.startswith("A strong answer would: Mutability plus")


async def test_unanswered_thread_cant_be_scored() -> None:
    thread = QuestionThread(question=Question(**question_data()))
    with pytest.raises(ScoringError, match="answered"):
        await score_thread(thread, "beginner", ScriptedLLM(ScoreDraft=draft()))


async def test_llm_failure_is_a_scoring_error_without_answer_text() -> None:
    thread = QuestionThread(
        question=Question(**question_data()), answer=Answer(text="my secret answer")
    )
    with pytest.raises(ScoringError) as info:
        await score_thread(
            thread, "beginner", ScriptedLLM(ScoreDraft=LLMUnavailable("Gemini is down"))
        )
    assert "Gemini is down" in str(info.value)
    assert "secret" not in str(info.value)
