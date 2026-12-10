"""Interviews: start, answer, end, finish, report, history.

Every call that changes an interview returns the whole view (state + chat), so the
screen simply shows what it gets back.
"""

import re
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Path, Response
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, StringConstraints

from app.api.services import Services, ServicesDep
from app.interview.errors import InvalidMove
from app.interview.flow import InterviewEngine
from app.models import (
    InterviewOptions,
    InterviewSetup,
    Level,
    Report,
    Session,
    SessionState,
    Speaker,
)
from app.reports import build_report, render_markdown
from app.storage import SessionSummary, summarize
from app.topics import find_topic

router = APIRouter(prefix="/interviews")

S = SessionState
CONVERSATION = {S.WARM_UP, S.QUESTION, S.FOLLOW_UP, S.CANDIDATE_QUESTIONS}
MAX_ANSWER_CHARS = 8_000
SessionId = Annotated[str, Path(pattern=r"^[0-9a-f]{12}$")]


class Message(BaseModel):
    speaker: Speaker
    text: str
    at: datetime


class SectionProgress(BaseModel):
    name: str  # e.g. "core skills"
    planned: int
    answered: int


class InterviewView(BaseModel):
    id: str
    topic: str
    topic_tuned: bool  # False: not one of the tuned topics, so less tested
    level: Level
    state: SessionState
    options: InterviewOptions
    messages: list[Message]
    planned: int  # questions in the outline
    answered: int
    sections: list[SectionProgress]  # in interview order, for the progress bar
    current_section: str | None  # the section of the question being asked
    waiting_for_answer: bool  # the candidate can type now
    report_ready: bool
    review_available: bool
    created_at: datetime


class HistoryItem(SessionSummary):
    overall_score: int | None = None  # out of 100; only once the interview is finished


class AnswerIn(BaseModel):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_ANSWER_CHARS)
    ]


class ReviewRetryOut(BaseModel):
    review_available: bool
    report: Report


def view(session: Session) -> InterviewView:
    plan = session.plan
    return InterviewView(
        id=session.id,
        topic=session.setup.topic,
        topic_tuned=find_topic(session.setup.topic) is not None,
        level=session.setup.level,
        state=session.state,
        options=session.setup.options,
        messages=[Message(speaker=e.speaker, text=e.text, at=e.at) for e in session.transcript],
        planned=sum(s.question_count for s in plan.sections) if plan else 0,
        answered=sum(1 for t in session.threads if t.answer is not None),
        sections=[
            SectionProgress(
                name=s.name,
                planned=s.question_count,
                answered=sum(
                    1
                    for t in session.threads
                    if t.question.section == s.name and t.answer is not None
                ),
            )
            for s in (plan.sections if plan else [])
        ],
        current_section=current.question.section if (current := session.current_thread) else None,
        waiting_for_answer=session.state in CONVERSATION,
        report_ready=session.state is S.REPORT,
        review_available=session.review is not None,
        created_at=session.created_at,
    )


def _history_item(session: Session) -> HistoryItem:
    # Scores stay hidden until the report is ready, also for paused interviews.
    score = build_report(session).overall_score if session.state is S.REPORT else None
    return HistoryItem(**summarize(session).model_dump(), overall_score=score)


def _session(services: Services, session_id: str) -> Session:
    engine = services.running(session_id)
    return engine.session if engine else services.store.load(session_id)


# --- history ---------------------------------------------------------------------------


@router.get("")
def list_interviews(services: ServicesDep) -> list[HistoryItem]:
    return [_history_item(s) for s in services.store.load_all()]


@router.get("/{session_id}")
def get_interview(services: ServicesDep, session_id: SessionId) -> InterviewView:
    return view(_session(services, session_id))


@router.delete("/{session_id}", status_code=204)
async def delete_interview(services: ServicesDep, session_id: SessionId) -> Response:
    async with services.lock(session_id):
        services.forget(session_id)  # stops background work first, so nothing re-saves it
        services.store.delete(session_id)
    return Response(status_code=204)


# --- the interview ---------------------------------------------------------------------


@router.post("", status_code=201)
async def start_interview(services: ServicesDep, setup: InterviewSetup) -> InterviewView:
    engine, _ = await InterviewEngine.start(
        setup, services.llm(), services.store, background=services.background
    )
    services.keep(engine)
    return view(engine.session)


@router.post("/{session_id}/answer")
async def answer(services: ServicesDep, session_id: SessionId, body: AnswerIn) -> InterviewView:
    async with services.lock(session_id):
        engine = await services.engine(session_id)
        await engine.answer(body.text)
        return view(engine.session)


@router.post("/{session_id}/end")
async def end_interview(services: ServicesDep, session_id: SessionId) -> InterviewView:
    async with services.lock(session_id):
        engine = await services.engine(session_id)
        await engine.end_interview()
        return view(engine.session)


@router.post("/{session_id}/finish")
async def finish(services: ServicesDep, session_id: SessionId) -> InterviewView:
    """Wait for the scores and write the final review (can take a little while)."""
    async with services.lock(session_id):
        session = _session(services, session_id)
        if session.state is not S.REPORT:
            engine = await services.engine(session_id)
            await engine.finish()
            session = engine.session
        return view(session)


# --- the report --------------------------------------------------------------------------


def _finished(services: Services, session_id: str) -> Session:
    session = _session(services, session_id)
    if session.state is not S.REPORT:
        raise InvalidMove("The report is ready only after the interview is finished")
    return session


@router.get("/{session_id}/report")
def get_report(services: ServicesDep, session_id: SessionId) -> Report:
    return build_report(_finished(services, session_id))


@router.get("/{session_id}/report.md")
def get_report_markdown(services: ServicesDep, session_id: SessionId) -> PlainTextResponse:
    session = _finished(services, session_id)
    slug = re.sub(r"[^a-z0-9]+", "-", session.setup.topic.lower()).strip("-")[:40] or "interview"
    filename = f"interview-report-{slug}-{session.created_at:%Y-%m-%d}.md"
    return PlainTextResponse(
        render_markdown(build_report(session)),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/{session_id}/review")
async def retry_review(services: ServicesDep, session_id: SessionId) -> ReviewRetryOut:
    """Try the final review again after it failed."""
    async with services.lock(session_id):
        _finished(services, session_id)
        engine = await services.engine(session_id)
        available = await engine.retry_review()
        return ReviewRetryOut(review_available=available, report=build_report(engine.session))
