"""Interview outline and question writing (fake LLM, no network)."""

import pytest
from interview_factory import question_draft, questions_draft
from llm_script import ScriptedLLM

from app.interview.errors import PlanningError
from app.interview.outline import (
    BEHAVIORAL,
    CORE,
    EXPERIENCE,
    MOTIVATION,
    WARM_UP,
    build_outline,
)
from app.interview.planner import (
    MAX_AVOID,
    KeyPointDraft,
    QuestionsDraft,
    RubricDraft,
    difficulty_spread,
    generate_section,
    pool_size,
    questions_from_draft,
)
from app.llm import LLMRateLimited
from app.models import (
    CandidateProfile,
    Dimension,
    InterviewSetup,
    JobRequirements,
    PlanSection,
)
from app.prompts import load_prompt

pytestmark = pytest.mark.anyio


def setup(**values: object) -> InterviewSetup:
    data = {"level": "intermediate", "topic": "backend developer"}
    data.update(values)
    return InterviewSetup(**data)


# --- outline -------------------------------------------------------------------


def test_outline_for_a_technical_topic() -> None:
    plan = build_outline(setup())
    assert [s.name for s in plan.sections] == [WARM_UP, CORE, BEHAVIORAL]
    assert [s.question_count for s in plan.sections] == [1, 4, 2]
    assert [s.difficulty for s in plan.sections] == [1, 3, 3]
    assert plan.questions == []


def test_resume_adds_an_experience_section() -> None:
    plan = build_outline(setup(resume_markdown="Backend Developer, Acme Corp"))
    assert [s.name for s in plan.sections] == [WARM_UP, CORE, EXPERIENCE, BEHAVIORAL]


def test_behavioral_topic_has_its_own_shape() -> None:
    plan = build_outline(setup(topic="General Behavioural"))
    assert [s.name for s in plan.sections] == [WARM_UP, BEHAVIORAL, MOTIVATION]
    assert plan.sections[1].question_count == 4


@pytest.mark.parametrize(("level", "difficulty"), [("beginner", 2), ("advanced", 4)])
def test_difficulty_follows_the_level(level: str, difficulty: int) -> None:
    plan = build_outline(setup(level=level))
    assert plan.sections[0].difficulty == 1  # warm-up is always easy
    assert plan.sections[1].difficulty == difficulty


def test_pool_has_spare_questions_spread_around_the_target() -> None:
    core = PlanSection(name=CORE, dimensions=["knowledge"], difficulty=3, question_count=4)
    warm = PlanSection(name=WARM_UP, dimensions=["communication"], difficulty=1, question_count=1)
    assert pool_size(core) == 6 and pool_size(warm) == 1
    assert difficulty_spread(core) == [3, 2, 4, 3, 2, 4]
    edge = PlanSection(name=CORE, dimensions=["knowledge"], difficulty=5, question_count=2)
    assert difficulty_spread(edge) == [5, 4, 5, 5]


# --- generate_section ----------------------------------------------------------


async def test_generate_section_adds_checked_questions_to_the_plan() -> None:
    s = setup()
    plan = build_outline(s)
    llm = ScriptedLLM(QuestionsDraft=questions_draft(6))
    questions = await generate_section(s, plan, CORE, llm)

    assert len(questions) == 6
    assert plan.questions == questions
    q = questions[0]
    assert q.section == CORE
    assert [k.id for k in q.key_points] == ["k1", "k2", "k3"]
    assert q.rubric.excellent == "Adds collisions and resizing."

    call = llm.calls[0]
    assert call.system == load_prompt("generate_questions")
    assert call.temperature == 0.7
    assert "Write 6 question(s) with these difficulties: 3, 2, 4, 3, 2, 4" in call.prompt
    assert "Level: intermediate" in call.prompt and "backend developer" in call.prompt


async def test_profile_job_and_past_questions_go_into_the_prompt() -> None:
    s = setup(
        profile=CandidateProfile(skills=["FastAPI"]),
        job=JobRequirements(must_have=["Kubernetes"]),
    )
    plan = build_outline(s)
    llm = ScriptedLLM(QuestionsDraft=questions_draft(1))
    await generate_section(s, plan, WARM_UP, llm, avoid=["What is REST?"])
    prompt = llm.calls[0].prompt
    assert "FastAPI" in prompt and "Kubernetes" in prompt
    assert "- What is REST?" in prompt


async def test_without_documents_the_prompt_says_none() -> None:
    s = setup()
    llm = ScriptedLLM(QuestionsDraft=questions_draft(1))
    await generate_section(s, build_outline(s), WARM_UP, llm)
    assert llm.calls[0].prompt.count("(none)") == 3  # profile, job, avoid


async def test_questions_already_in_the_plan_are_avoided() -> None:
    s = setup()
    plan = build_outline(s)
    repeat = question_draft(text="Explain indexes in SQL.")
    llm = ScriptedLLM(
        QuestionsDraft=[
            QuestionsDraft(questions=[repeat]),
            QuestionsDraft(questions=[repeat, question_draft()]),
        ]
    )
    await generate_section(s, plan, WARM_UP, llm)
    await generate_section(s, plan, CORE, llm)
    texts = [q.text for q in plan.questions]
    assert texts.count("Explain indexes in SQL.") == 1
    assert "- Explain indexes in SQL." in llm.calls[1].prompt


async def test_llm_failure_and_empty_answers_raise_planning_error() -> None:
    s = setup()
    plan = build_outline(s)
    with pytest.raises(PlanningError, match="rate limit"):
        await generate_section(
            s, plan, CORE, ScriptedLLM(QuestionsDraft=LLMRateLimited("rate limit"))
        )
    with pytest.raises(PlanningError, match="no usable"):
        await generate_section(s, plan, CORE, ScriptedLLM(QuestionsDraft=QuestionsDraft()))
    with pytest.raises(PlanningError, match="no section"):
        await generate_section(s, plan, "lunch", ScriptedLLM(QuestionsDraft=questions_draft(1)))
    assert plan.questions == []


# --- clean-up of drafts --------------------------------------------------------

CORE_SECTION = PlanSection(
    name=CORE,
    dimensions=["knowledge", "problem_solving", "communication"],
    difficulty=3,
    question_count=4,
)


def test_drafts_are_cleaned() -> None:
    draft = QuestionsDraft(
        questions=[
            question_draft(
                text="  What   is a deadlock? ", dimensions=["integrity", "Knowledge", "made_up"]
            ),
            question_draft(text="what is a deadlock?"),  # repeat (any capitalisation)
            question_draft(text="No rubric", rubric=RubricDraft(weak="w", solid="", excellent="e")),
            question_draft(text="No key points", key_points=[KeyPointDraft(text="  ")]),
            question_draft(text="Odd difficulty", difficulty=9, dimensions=["behavioral"]),
            question_draft(
                text="No core point",
                key_points=[
                    KeyPointDraft(text="a", core=False),
                    KeyPointDraft(text="a", core=False),
                    KeyPointDraft(text="b", core=False),
                ],
            ),
        ]
    )
    questions = questions_from_draft(draft, CORE_SECTION, avoid=["Already asked?"])
    assert [q.text for q in questions] == ["What is a deadlock?", "Odd difficulty", "No core point"]
    assert questions[0].dimensions == [Dimension.KNOWLEDGE]  # integrity and unknown dropped
    assert questions[1].dimensions == list(CORE_SECTION.dimensions)  # nothing allowed: all
    assert questions[1].difficulty == 2  # invalid: taken from the spread
    assert [(k.text, k.core) for k in questions[2].key_points] == [("a", True), ("b", False)]


def test_avoid_list_and_pool_size_limit() -> None:
    draft = questions_draft(10)
    questions = questions_from_draft(draft, CORE_SECTION, avoid=[draft.questions[0].text])
    assert len(questions) == 6
    assert draft.questions[0].text not in [q.text for q in questions]


@pytest.mark.anyio
async def test_avoid_list_keeps_the_newest_questions() -> None:
    s = setup()
    llm = ScriptedLLM(QuestionsDraft=questions_draft(1))
    past = [f"Past question {n}?" for n in range(MAX_AVOID + 10)]  # newest first
    await generate_section(s, build_outline(s), WARM_UP, llm, avoid=past)
    assert "Past question 0?" in llm.calls[0].prompt
    assert f"Past question {MAX_AVOID}?" not in llm.calls[0].prompt
