"""Being asked about and judged on only the chosen skills (scripted LLM, no network)."""

import itertools
from pathlib import Path
from typing import Any

import pytest
from api_client import api_client
from interview_factory import question_draft, questions_for_any_section, score_for_any_thread
from llm_script import ScriptedLLM
from pydantic import ValidationError

from app.interview.errors import InvalidSkills
from app.interview.flow import FollowUpDraft, InterviewEngine
from app.interview.outline import (
    BEHAVIORAL,
    CORE,
    EXPERIENCE,
    MOTIVATION,
    OPENING,
    available_skills,
    build_outline,
)
from app.interview.planner import QuestionsDraft
from app.models import InterviewSetup, SessionState
from app.progress import build_progress
from app.reports import build_report, render_markdown
from app.scoring.review import ReviewDraft
from app.storage import SessionStore

TECHNICAL = "backend developer"
SOFT = "General behavioral"
RESUME = "Backend developer at a payments company."


def setup(skills: list[str] | None, topic: str = TECHNICAL, **values: Any) -> InterviewSetup:
    return InterviewSetup(level="intermediate", topic=topic, skills=skills, **values)


def outline(skills: list[str] | None, topic: str = TECHNICAL, **values: Any) -> dict[str, int]:
    plan = build_outline(setup(skills, topic, **values))
    return {s.name: s.question_count for s in plan.sections}


# --- the choice --------------------------------------------------------------------


def test_the_choice_is_checked_and_has_a_fixed_order() -> None:
    assert setup(None).skills is None
    assert setup(["communication", "knowledge", "communication"]).skills == [
        "knowledge",
        "communication",
    ]
    for bad in ([], ["integrity"], ["charm"]):
        with pytest.raises(ValidationError):
            setup(bad)


# --- the outline -------------------------------------------------------------------


@pytest.mark.parametrize("topic", [TECHNICAL, SOFT])
@pytest.mark.parametrize("resume", [None, RESUME])
def test_every_choice_covers_exactly_the_chosen_skills(topic: str, resume: str | None) -> None:
    offered = available_skills(topic)
    for size in range(1, len(offered) + 1):
        for chosen in itertools.combinations(offered, size):
            plan = build_outline(setup(list(chosen), topic, resume_markdown=resume))
            assert {d for s in plan.sections for d in s.dimensions} == set(chosen)
            assert plan.sections[0].name == OPENING
            assert plan.sections[0].question_count == 1
            assert 3 <= sum(s.question_count for s in plan.sections) <= 7


def test_outlines_for_some_choices() -> None:
    assert outline(["knowledge"]) == {OPENING: 1, CORE: 5}
    assert outline(["communication"]) == {OPENING: 1, CORE: 3, BEHAVIORAL: 2}
    assert outline(["motivation"]) == {OPENING: 1, MOTIVATION: 2}
    assert outline(["problem_solving", "collaboration"]) == {OPENING: 1, CORE: 3, BEHAVIORAL: 2}
    # a resume question tests knowledge, so it needs knowledge to be chosen
    assert EXPERIENCE in outline(["knowledge"], resume_markdown=RESUME)
    assert EXPERIENCE not in outline(["problem_solving"], resume_markdown=RESUME)


def test_the_opening_is_easier() -> None:
    plan = build_outline(setup(["knowledge"]))
    assert [s.difficulty for s in plan.sections] == [2, 3]


def test_a_behavioral_topic_cant_test_knowledge() -> None:
    with pytest.raises(InvalidSkills, match="Topic knowledge and Problem solving can't be tested"):
        build_outline(setup(["knowledge", "problem_solving", "behavioral"], SOFT))


# --- a whole interview -------------------------------------------------------------


def model(**overrides: Any) -> ScriptedLLM:
    review = ReviewDraft(
        summary="Solid.",
        communication_habits=["Answers first."],
        your_questions="You asked good questions.",
        confidence_tips=["Say it without 'maybe'."],
        top_three=["Give examples."],
    )
    handlers: dict[str, Any] = {
        "QuestionsDraft": questions_for_any_section,
        "FollowUpDraft": FollowUpDraft(action="move_on"),
        "ScoreDraft": score_for_any_thread(),
        "ReviewDraft": review,
        "text": "The team works on payments.",
    }
    return ScriptedLLM(**{**handlers, **overrides})


async def run(
    tmp_path: Path, skills: list[str] | None, llm: ScriptedLLM
) -> tuple[InterviewEngine, str]:
    engine, turn = await InterviewEngine.start(
        setup(skills), llm, SessionStore(tmp_path / "data"), background=False
    )
    while engine.session.state in {
        SessionState.WARM_UP,
        SessionState.QUESTION,
        SessionState.FOLLOW_UP,
    }:
        await engine.answer("A hash map stores keys in buckets.")
    await engine.answer("No questions, thanks.")
    await engine.finish()
    return engine, turn.text


@pytest.mark.anyio
async def test_only_the_chosen_skills_are_asked_and_judged(tmp_path: Path) -> None:
    llm = model()
    engine, greeting = await run(tmp_path, ["problem_solving", "behavioral"], llm)
    session = engine.session

    assert "focused on problem solving, behavioral examples" in greeting
    assert session.threads[0].question.section == OPENING
    asked = {d for t in session.threads for d in t.question.dimensions}
    assert asked == {"problem_solving", "behavioral"}
    for call in llm.calls_for("QuestionsDraft"):
        assert "Focus of the interview: only problem solving, behavioral" in call.prompt
    assert "Judge: only problem solving, behavioral examples" in (
        llm.calls_for("ReviewDraft")[0].prompt
    )

    report = build_report(session)
    assert report.judged_on == ["Problem solving", "Behavioral examples"]
    assert [d.dimension for d in report.dimensions] == ["problem_solving", "behavioral"]
    assert report.overall_answers == len(session.threads)  # no warm-up, every answer counts
    # nothing about skills that weren't chosen
    assert report.communication_habits == []
    assert report.confidence_tips == []
    assert report.your_questions is None
    assert "Judged only on: Problem solving, Behavioral examples" in render_markdown(report)


@pytest.mark.anyio
async def test_everything_is_still_the_default(tmp_path: Path) -> None:
    llm = model()
    engine, greeting = await run(tmp_path, None, llm)
    assert "focused on" not in greeting
    assert "Focus of the interview: (none" in llm.calls_for("QuestionsDraft")[0].prompt
    report = build_report(engine.session)
    assert report.judged_on is None
    assert report.communication_habits == ["Answers first."]
    assert report.your_questions
    assert "Judged only on" not in render_markdown(report)


@pytest.mark.anyio
async def test_a_question_cant_bring_in_another_skill(tmp_path: Path) -> None:
    """Even if the model tags a question with other skills, only the chosen ones stay."""

    def off_topic(call: object) -> QuestionsDraft:
        draft = questions_for_any_section(call)
        return QuestionsDraft(
            questions=[
                question_draft(text=q.text, dimensions=["motivation", "communication"])
                for q in draft.questions
            ]
        )

    engine, _ = await run(tmp_path, ["knowledge"], model(QuestionsDraft=off_topic))
    assert {d for t in engine.session.threads for d in t.question.dimensions} == {"knowledge"}
    assert [d.dimension for d in build_report(engine.session).dimensions] == ["knowledge"]


@pytest.mark.anyio
async def test_progress_keeps_different_choices_apart(tmp_path: Path) -> None:
    sessions = []
    for n, skills in enumerate((None, ["knowledge"], ["knowledge"])):
        engine, _ = await run(tmp_path / str(n), skills, model())
        sessions.append(engine.session)
    tracks = build_progress(sessions, []).tracks
    assert {(tuple(t.judged_on or []), len(t.interviews)) for t in tracks} == {
        ((), 1),
        (("Topic knowledge",), 2),
    }


# --- the API -----------------------------------------------------------------------


def test_outline_preview(tmp_path: Path) -> None:
    with api_client(tmp_path, model()) as client:
        everything = client.get("/api/outline").json()
        assert everything["questions"] == 7
        assert all(s["available"] for s in everything["skills"])
        assert len(everything["skills"]) == 6

        focused = client.get("/api/outline", params={"topic": "React", "skills": ["motivation"]})
        assert focused.json()["questions"] == 3

        # skills the topic can't test are marked, and ignored if they were picked
        soft = client.get("/api/outline", params={"topic": SOFT, "skills": ["knowledge"]}).json()
        assert [s["id"] for s in soft["skills"] if not s["available"]] == [
            "knowledge",
            "problem_solving",
        ]
        assert soft["questions"] == 6


def test_skills_that_dont_fit_the_topic_are_refused(tmp_path: Path) -> None:
    with api_client(tmp_path, model()) as client:
        body = {"level": "beginner", "topic": SOFT, "skills": ["knowledge"]}
        response = client.post("/api/interviews", json=body)
        assert response.status_code == 422
        assert "can't be tested with a behavioral topic" in response.text
        assert client.get("/api/interviews").json() == []  # nothing was saved
