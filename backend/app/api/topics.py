"""The tuned topics, for suggestions on the setup screen."""

from fastapi import APIRouter
from pydantic import BaseModel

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
