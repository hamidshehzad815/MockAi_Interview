"""For the setup screen: the tuned topics, and what an interview will look like."""

from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.interview.outline import available_skills, build_outline
from app.models import Dimension, InterviewSetup, Level
from app.models.common import DIMENSION_LABELS, SCORED_DIMENSIONS
from app.topics import TUNED_TOPICS, find_topic

router = APIRouter()


class TopicOut(BaseModel):
    slug: str
    title: str


class TopicCheck(BaseModel):
    tuned: bool
    title: str | None = None  # the tuned topic it matches


@router.get("/topics")
def list_topics() -> list[TopicOut]:
    return [TopicOut(slug=t.slug, title=t.title) for t in TUNED_TOPICS]


@router.get("/topics/check")
def check_topic(topic: str) -> TopicCheck:
    tuned = find_topic(topic[:200])
    return TopicCheck(tuned=tuned is not None, title=tuned.title if tuned else None)


class SkillOut(BaseModel):
    id: Dimension
    label: str
    available: bool  # False: this topic can't test it


class SectionOut(BaseModel):
    name: str
    questions: int


class OutlineOut(BaseModel):
    questions: int
    sections: list[SectionOut]
    skills: list[SkillOut]


@router.get("/outline")
def preview_outline(
    topic: Annotated[str, Query(max_length=200)] = "",
    skills: Annotated[list[Dimension] | None, Query()] = None,
    resume: bool = False,
) -> OutlineOut:
    """The questions an interview would have. Skills the topic can't test are ignored."""
    topic = topic.strip() or "any topic"
    available = available_skills(topic)
    setup = InterviewSetup(
        level=Level.INTERMEDIATE,  # the level changes the difficulty, not the outline
        topic=topic,
        skills=[s for s in skills or [] if s in available] or None,
        resume_markdown="(a resume)" if resume else None,
    )
    sections = build_outline(setup).sections
    return OutlineOut(
        questions=sum(s.question_count for s in sections),
        sections=[SectionOut(name=s.name, questions=s.question_count) for s in sections],
        skills=[
            SkillOut(id=d, label=DIMENSION_LABELS[d], available=d in available)
            for d in Dimension
            if d in SCORED_DIMENSIONS
        ],
    )
