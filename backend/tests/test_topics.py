"""Tuned topics: matching, guides, and where they are used."""

from pathlib import Path

import pytest
from api_client import api_client
from interview_factory import questions_for_any_section
from llm_script import ScriptedLLM

from app.interview.outline import BEHAVIORAL, CORE, build_outline
from app.interview.planner import NO_GUIDE, generate_section
from app.models import InterviewSetup
from app.topics import TUNED_TOPICS, find_topic, load_guide


@pytest.mark.parametrize(
    ("topic", "slug"),
    [
        ("Backend developer", "backend_developer"),
        ("Senior Back-End Engineer (Python)", "backend_developer"),
        ("FastAPI developer", "backend_developer"),
        ("front end developer", "frontend_developer"),
        ("React Developer", "frontend_developer"),
        ("Junior Data Analyst", "data_analyst"),
        ("Product Owner", "product_manager"),
        ("Technical PM", "product_manager"),
        ("General behavioral", "general_behavioral"),
        ("Behavioural interview for backend roles", "general_behavioral"),
        ("soft skills", "general_behavioral"),
        ("python developer", None),
        ("machine learning engineer", None),
        ("pharmacist", None),  # "pm" only as a whole word
        ("data scientist", None),
    ],
)
def test_find_topic(topic: str, slug: str | None) -> None:
    tuned = find_topic(topic)
    assert (tuned.slug if tuned else None) == slug


@pytest.mark.parametrize("tuned", TUNED_TOPICS, ids=lambda t: t.slug)
def test_every_guide_has_all_parts(tuned: object) -> None:
    guide = tuned.guide  # type: ignore[attr-defined]
    for part in ["## Key areas", "## By level", "**Beginner", "**Intermediate", "**Advanced"]:
        assert part in guide
    assert "## Strong answers include" in guide and "## Example questions" in guide
    assert "{" not in guide and "}" not in guide  # safe inside a format() template


def test_unknown_guide_is_refused() -> None:
    with pytest.raises(FileNotFoundError):
        load_guide("../secrets")


def test_soft_skills_topic_gets_the_behavioral_outline() -> None:
    plan = build_outline(InterviewSetup(level="beginner", topic="soft skills"))
    assert BEHAVIORAL in [s.name for s in plan.sections]
    assert CORE not in [s.name for s in plan.sections]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("topic", "expected"), [("Backend engineer", "REST design"), ("python developer", NO_GUIDE)]
)
async def test_planner_prompt_has_the_guide(topic: str, expected: str) -> None:
    setup = InterviewSetup(level="intermediate", topic=topic)
    llm = ScriptedLLM(QuestionsDraft=questions_for_any_section)
    await generate_section(setup, build_outline(setup), CORE, llm)
    prompt = llm.calls[0].prompt
    assert "<guide>" in prompt and expected in prompt
    assert "Using the topic guide" in llm.calls[0].system


def test_topics_api(tmp_path: Path) -> None:
    with api_client(tmp_path / "data", None) as client:
        topics = client.get("/api/topics").json()
        assert [t["title"] for t in topics] == [t.title for t in TUNED_TOPICS]
        check = client.get("/api/topics/check", params={"topic": "React developer"}).json()
        assert check == {"tuned": True, "title": "Frontend developer"}
        check = client.get("/api/topics/check", params={"topic": "chef"}).json()
        assert check == {"tuned": False, "title": None}
