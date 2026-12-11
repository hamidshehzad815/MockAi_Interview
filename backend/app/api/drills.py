"""Drill mode: practise one question, get a score right away, try again.

A drill never sends the rubric or the key points before they matter: what was missing
and a stronger answer come only with the feedback on an attempt.
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path, Response
from pydantic import BaseModel, Field, StringConstraints

from app.api.services import ServicesDep
from app.drill import (
    WeakQuestion,
    add_attempt,
    attempt_score,
    best_score,
    new_question_drill,
    original_score,
    start_from_interview,
    weak_questions,
)
from app.models import Drill, DrillAttempt, DrillSource, Level
from app.models.report import DimensionBand
from app.models.setup import Topic
from app.reports import question_feedback
from app.storage import NotFound
from app.topics import find_topic

router = APIRouter(prefix="/drills")

MAX_ANSWER_CHARS = 8_000
MAX_SECONDS = 24 * 60 * 60
RecordId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{12}$")]
DrillId = Annotated[str, Path(pattern=r"^[0-9a-f]{12}$")]


class FromInterviewIn(BaseModel):
    session_id: RecordId
    thread_id: RecordId  # the question, as in the report


class NewQuestionIn(BaseModel):
    topic: Topic
    level: Level
    behavioral: bool = False  # about past situations instead of the topic's skills


class AttemptIn(BaseModel):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_ANSWER_CHARS)
    ]
    seconds: float | None = Field(default=None, ge=0, le=MAX_SECONDS)  # time taken to answer


class SkillFeedback(DimensionBand):
    quotes: list[str]  # from the answer
    reason: str


class AttemptOut(BaseModel):
    id: str
    at: datetime
    answer: str
    seconds: float | None
    score: int  # out of 5
    skills: list[SkillFeedback]
    strengths: list[str]
    gaps: list[str]
    missing: list[str]  # core key points the answer didn't cover
    better_answer: str
    confidence_tips: list[str]


class DrillSummary(BaseModel):
    id: str
    topic: str
    level: Level
    source: DrillSource
    question: str
    original_score: int | None  # in the interview; None for a new question
    first_score: int | None
    latest_score: int | None
    best_score: int | None
    attempt_count: int
    created_at: datetime
    updated_at: datetime


class DrillView(DrillSummary):
    topic_tuned: bool
    section: str
    difficulty: int
    session_id: str | None  # the interview it came from, if that still exists
    attempts: list[AttemptOut]  # oldest first


def _attempt(drill: Drill, attempt: DrillAttempt) -> AttemptOut:
    feedback = question_feedback(drill.thread(attempt.id, attempt.answer), attempt.score)
    details = {d.dimension: d for d in attempt.score.dimension_scores}
    return AttemptOut(
        id=attempt.id,
        at=attempt.answer.metadata.submitted_at,
        answer=attempt.answer.text,
        seconds=feedback.answer_seconds,
        score=attempt_score(attempt),
        skills=[
            SkillFeedback(
                **band.model_dump(),
                quotes=details[band.dimension].evidence,
                reason=details[band.dimension].reason,
            )
            for band in feedback.bands
        ],
        strengths=feedback.strengths,
        gaps=feedback.gaps,
        missing=feedback.missing,
        better_answer=attempt.score.better_answer,
        confidence_tips=feedback.confidence_tips,
    )


def _summary(drill: Drill) -> DrillSummary:
    scores = [attempt_score(a) for a in drill.attempts]
    return DrillSummary(
        id=drill.id,
        topic=drill.topic,
        level=drill.level,
        source=drill.source,
        question=drill.question.text,
        original_score=original_score(drill),
        first_score=scores[0] if scores else None,
        latest_score=scores[-1] if scores else None,
        best_score=best_score(drill),
        attempt_count=len(scores),
        created_at=drill.created_at,
        updated_at=drill.updated_at,
    )


def _view(services: ServicesDep, drill: Drill) -> DrillView:
    origin = drill.session_id
    return DrillView(
        **_summary(drill).model_dump(),
        topic_tuned=find_topic(drill.topic) is not None,
        section=drill.question.section,
        difficulty=drill.question.difficulty,
        session_id=origin if origin and services.store.exists(origin) else None,
        attempts=[_attempt(drill, a) for a in drill.attempts],
    )


# --- lists ----------------------------------------------------------------------------


@router.get("")
def list_drills(services: ServicesDep) -> list[DrillSummary]:
    """Every drill, last practised first."""
    return [_summary(d) for d in services.drills.load_all()]


@router.get("/weak-questions")
def list_weak_questions(services: ServicesDep) -> list[WeakQuestion]:
    """Questions from past interviews worth practising, weakest first."""
    return weak_questions(services.store.load_all(), services.drills.load_all())


# --- one drill ------------------------------------------------------------------------


@router.post("/from-interview")
async def practise_interview_question(services: ServicesDep, body: FromInterviewIn) -> DrillView:
    """Practise a question of a finished interview; continues its drill if there is one."""
    async with services.lock(body.thread_id):  # a double click must not start two drills
        running = services.running(body.session_id)
        session = running.session if running else services.store.load(body.session_id)
        drill = start_from_interview(session, body.thread_id, services.drills)
        if drill is None:
            raise NotFound("This question isn't in the interview, or it wasn't answered.")
        return _view(services, drill)


@router.post("/new", status_code=201)
async def practise_new_question(services: ServicesDep, body: NewQuestionIn) -> DrillView:
    """Write a new question and start a drill with it."""
    drill = await new_question_drill(
        body.topic,
        body.level,
        services.llm(),
        sessions=services.store,
        drills=services.drills,
        behavioral=body.behavioral,
    )
    return _view(services, drill)


@router.get("/{drill_id}")
def get_drill(services: ServicesDep, drill_id: DrillId) -> DrillView:
    return _view(services, services.drills.load(drill_id))


@router.post("/{drill_id}/attempts")
async def answer_drill(services: ServicesDep, drill_id: DrillId, body: AttemptIn) -> DrillView:
    """Score an answer right away. Returns the whole drill, the new attempt last."""
    async with services.lock(drill_id):
        drill = services.drills.load(drill_id)
        await add_attempt(drill, body.text, services.llm(), services.drills, seconds=body.seconds)
        return _view(services, drill)


@router.delete("/{drill_id}", status_code=204)
async def delete_drill(services: ServicesDep, drill_id: DrillId) -> Response:
    async with services.lock(drill_id):
        services.drills.delete(drill_id)
    return Response(status_code=204)
