"""The final review across the whole interview (fake LLM, no network)."""

from typing import Any

import pytest
from factories import PRIVATE_TEXT, make_thread, plan_data, question_data, score_data
from llm_script import ScriptedLLM

from app.llm import LLMUnavailable
from app.models import (
    Answer,
    InterviewPlan,
    InterviewSetup,
    Level,
    Question,
    QuestionThread,
    Session,
    ThreadScore,
)
from app.prompts import load_prompt
from app.scoring import ReviewError, review_interview
from app.scoring.review import (
    AreaDraft,
    ContradictionDraft,
    GapDraft,
    ReviewDraft,
    highest_level_shown,
)

pytestmark = pytest.mark.anyio

LED = "I led the payments team at my last job for two years."
NEVER_LED = "I have never led a team, I was always an individual contributor."


def session(level: str = "beginner", resume: str | None = PRIVATE_TEXT) -> Session:
    """Q1 = t1 (scored, one follow-up), Q2 = t2, Q3 = t3, plus an unanswered t4."""
    questions = [question_data(id=f"q{n}", text=f"Question {n}?") for n in (2, 3, 4)]
    result = Session(
        setup=InterviewSetup(level=level, topic="python developer", resume_markdown=resume),
        plan=InterviewPlan(**plan_data(questions=[question_data(), *questions])),
        state="scoring_final",
    )
    result.add_thread(make_thread(follow_ups=1))
    for n, text in ((2, LED), (3, NEVER_LED)):
        result.add_thread(
            QuestionThread(
                id=f"t{n}", question=Question(**questions[n - 2]), answer=Answer(text=text)
            )
        )
    result.add_thread(QuestionThread(id="t4", question=Question(**questions[2])))
    result.add_score(ThreadScore(**score_data()))
    return result


def draft(**overrides: Any) -> ReviewDraft:
    data: dict[str, Any] = {
        "summary": "  You know the basics well.   Next, add examples.  ",
        "contradictions": [
            ContradictionDraft(
                first_quote="I led the payments team",
                first_question="Q2",
                second_quote="I have never led a team",
                second_question="Q3",
                note="Make your leadership story consistent.",
            )
        ],
        "recurring_gaps": [GapDraft(gap="No examples.", questions=["Q1", "Q3"])],
        "communication_habits": ["Answers first, then explains."],
        "area_levels": [
            AreaDraft(area="Data types", level="beginner", questions=["Q1"], reason="Basics ok.")
        ],
        "your_questions": "You asked a thoughtful question about the team.",
        "confidence_tips": [],
        "top_three": ["Give a real example.", "Use numbers.", "Answer first."],
    }
    data.update(overrides)
    return ReviewDraft(**data)


async def review(s: Session, d: ReviewDraft) -> Any:
    return await review_interview(s, ScriptedLLM(ReviewDraft=d))


async def test_review_follows_the_draft() -> None:
    s = session()
    llm = ScriptedLLM(ReviewDraft=draft())
    result = await review_interview(s, llm)

    assert result.summary == "You know the basics well. Next, add examples."
    [contradiction] = result.contradictions
    assert (contradiction.first_thread_id, contradiction.second_thread_id) == ("t2", "t3")
    assert result.recurring_gaps[0].thread_ids == ["t1", "t3"]
    assert result.area_levels[0].level is Level.BEGINNER
    assert result.top_three == ["Give a real example.", "Use numbers.", "Answer first."]
    s.review = result  # fits the session

    call = llm.calls[0]
    assert call.system == load_prompt("final_review")
    assert call.temperature == 0.0
    assert "## Q1 (section: core skills, difficulty 2)" in call.prompt
    assert f"Candidate: {LED}" in call.prompt
    assert "## Q4" not in call.prompt  # unanswered
    assert "Key points unprompted: Lists are mutable, tuples are immutable" in call.prompt
    assert "Key points prompted: Tuples can be dict keys" in call.prompt
    assert "Score knowledge: 4 (Strong)." in call.prompt
    assert "## Q2 (section: core skills, difficulty 2)\nInterviewer: Question 2?" in call.prompt
    assert "(not scored)" in call.prompt
    assert PRIVATE_TEXT in call.prompt  # the redacted resume
    assert "(none asked)" in call.prompt


async def test_invented_contradiction_quotes_are_dropped() -> None:
    bad = [
        ContradictionDraft(
            first_quote="I invented this",
            first_question="Q2",
            second_quote="I have never led a team",
            second_question="Q3",
            note="n",
        ),
        ContradictionDraft(
            first_quote="I led the payments team",
            first_question="Q2",
            second_quote="I was a manager at Acme",  # not in the resume
            second_question="resume",
            note="n",
        ),
        ContradictionDraft(  # both quotes from the same answer
            first_quote="I led the payments team",
            first_question="Q2",
            second_quote="for two years",
            second_question="Q2",
            note="n",
        ),
    ]
    result = await review(session(), draft(contradictions=bad))
    assert result.contradictions == []


async def test_contradiction_with_the_resume_and_a_wrong_label() -> None:
    item = ContradictionDraft(
        first_quote="i LED the payments team",
        first_question="Q1",  # the quote is really in Q2
        second_quote="worked at Acme",
        second_question="Resume",
        note="Check that your roles match your resume.",
    )
    [contradiction] = (await review(session(), draft(contradictions=[item]))).contradictions
    assert contradiction.first_thread_id == "t2"
    assert contradiction.from_resume


async def test_recurring_gaps_need_two_answered_questions() -> None:
    gaps = [
        GapDraft(gap="Only once.", questions=["Q1"]),
        GapDraft(gap="Unknown labels.", questions=["Q1", "Q9", "Q4"]),
        GapDraft(gap="Real.", questions=["q2", "Question 3", "Q2"]),
    ]
    result = await review(session(), draft(recurring_gaps=gaps))
    assert [(g.gap, g.thread_ids) for g in result.recurring_gaps] == [("Real.", ["t2", "t3"])]


@pytest.mark.parametrize(
    ("chosen", "claimed", "shown"),
    [
        ("beginner", "advanced", "intermediate"),
        ("beginner", "intermediate", "intermediate"),
        ("intermediate", "advanced", "advanced"),
        ("advanced", "beginner", "beginner"),
    ],
)
async def test_area_level_is_at_most_one_above_the_chosen_level(
    chosen: str, claimed: str, shown: str
) -> None:
    area = AreaDraft(area="Data types", level=claimed, questions=["Q1"], reason="r")
    result = await review(session(level=chosen), draft(area_levels=[area]))
    assert result.area_levels[0].level is Level(shown)


def test_highest_level_shown() -> None:
    assert highest_level_shown(Level.ADVANCED) is Level.ADVANCED


async def test_areas_without_a_level_or_questions_are_dropped() -> None:
    areas = [
        AreaDraft(area="A", level="expert", questions=["Q1"], reason="r"),
        AreaDraft(area="B", level="beginner", questions=["Q9"], reason="r"),
        AreaDraft(area="", level="beginner", questions=["Q1"], reason="r"),
    ]
    assert (await review(session(), draft(area_levels=areas))).area_levels == []


async def test_lists_are_cleaned_and_capped() -> None:
    result = await review(
        session(),
        draft(
            top_three=["One.", " One. ", "Two.", "", "Three.", "Four."],
            communication_habits=[f"Habit {n}" for n in range(9)],
            your_questions="   ",
        ),
    )
    assert result.top_three == ["One.", "Two.", "Three."]
    assert len(result.communication_habits) == 4
    assert result.your_questions is None


async def test_empty_summary_or_llm_failure_raises_review_error() -> None:
    with pytest.raises(ReviewError, match="summary"):
        await review(session(), draft(summary="  "))
    llm = ScriptedLLM(ReviewDraft=LLMUnavailable("down"))
    with pytest.raises(ReviewError, match="Could not write the final review"):
        await review_interview(session(), llm)


async def test_nothing_answered_means_no_call() -> None:
    s = Session(
        setup=InterviewSetup(level="beginner", topic="python developer"),
        plan=InterviewPlan(**plan_data()),
        state="scoring_final",
    )
    llm = ScriptedLLM(ReviewDraft=draft())
    with pytest.raises(ReviewError, match="No question was answered"):
        await review_interview(s, llm)
    assert llm.calls == []


async def test_long_resume_is_shortened_in_the_prompt() -> None:
    llm = ScriptedLLM(ReviewDraft=draft(contradictions=[]))
    await review_interview(session(resume="word " * 5000), llm)
    assert "[…]" in llm.calls[0].prompt
    assert len(llm.calls[0].prompt) < 20_000
