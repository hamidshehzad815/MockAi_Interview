"""Progress: how scores change over interviews and practice. Plain code, no LLM.

- Scores are judged for a level, and an interview can be about some skills only, so only
  interviews with the same topic, level **and** chosen skills are compared. Each such
  group is a track. Different names of one tuned topic ("React developer", "Frontend
  developer") are the same topic.
- Everything uses the numbers the report shows (see reports/builder.py), and only
  finished interviews with a score count.
"""

from datetime import datetime

from pydantic import BaseModel

from app.drill import MASTERED_AT, attempt_score, best_score, original_score
from app.models import Dimension, Drill, Level, Report, Session, SessionState
from app.reports import build_report
from app.reports.builder import DIMENSION_LABELS, DIMENSION_ORDER
from app.topics import find_topic


class SkillPoint(BaseModel):
    interview_id: str
    score: float  # out of 5
    answers: int  # how many answers it is based on


class SkillTrend(BaseModel):
    dimension: Dimension
    label: str
    points: list[SkillPoint]  # oldest first; interviews that didn't test it are left out


class InterviewPoint(BaseModel):
    id: str
    at: datetime
    overall_score: int  # out of 100
    answers: int


class Track(BaseModel):
    """Interviews that can be compared: the same topic, level and chosen skills."""

    key: str
    topic: str
    level: Level
    judged_on: list[str] | None  # names of the chosen skills; None: everything
    interviews: list[InterviewPoint]  # oldest first
    skills: list[SkillTrend]


class PractisedQuestion(BaseModel):
    drill_id: str
    question: str
    topic: str
    level: Level
    start_score: int  # in the interview, or else the first try
    best_score: int
    tries: int
    last_at: datetime


class PracticeProgress(BaseModel):
    questions: list[PractisedQuestion]  # biggest improvement first, then newest
    tries: int
    improved: int  # questions whose best try beats the start
    strong: int  # questions with a best score of 4 or 5


class Progress(BaseModel):
    tracks: list[Track]  # the one with the newest interview first
    practice: PracticeProgress


def build_progress(sessions: list[Session], drills: list[Drill]) -> Progress:
    return Progress(tracks=_tracks(sessions), practice=_practice(drills))


# --- interviews ------------------------------------------------------------------------


def _topic(name: str) -> tuple[str, str]:
    """(key, title) of a topic: names of the same tuned topic share one."""
    tuned = find_topic(name)
    if tuned is not None:
        return tuned.slug, tuned.title
    clean = " ".join(name.split())
    return clean.casefold(), clean


def _tracks(sessions: list[Session]) -> list[Track]:
    groups: dict[str, list[Report]] = {}
    for session in sorted(sessions, key=lambda s: s.created_at):
        if session.state is not SessionState.REPORT:
            continue  # scores stay hidden until the interview is finished
        report = build_report(session)
        if report.overall_score is not None:
            skills = "+".join(session.setup.skills or ["everything"])
            key = f"{_topic(report.topic)[0]}/{report.level.value}/{skills}"
            groups.setdefault(key, []).append(report)

    tracks = [
        Track(
            key=key,
            topic=_topic(reports[-1].topic)[1],
            level=reports[-1].level,
            judged_on=reports[-1].judged_on,
            interviews=[
                InterviewPoint(
                    id=r.session_id,
                    at=r.created_at,
                    overall_score=r.overall_score,
                    answers=r.overall_answers,
                )
                for r in reports
            ],
            skills=_skills(reports),
        )
        for key, reports in groups.items()
    ]
    return sorted(tracks, key=lambda t: t.interviews[-1].at, reverse=True)


def _skills(reports: list[Report]) -> list[SkillTrend]:
    trends = []
    for dimension in DIMENSION_ORDER:
        points = [
            SkillPoint(interview_id=r.session_id, score=d.score, answers=d.question_count)
            for r in reports
            for d in r.dimensions
            if d.dimension is dimension
        ]
        if points:
            trends.append(
                SkillTrend(dimension=dimension, label=DIMENSION_LABELS[dimension], points=points)
            )
    return trends


# --- practice ---------------------------------------------------------------------------


def _practice(drills: list[Drill]) -> PracticeProgress:
    questions = []
    for drill in drills:
        best = best_score(drill)
        if best is None:
            continue  # not tried yet
        questions.append(
            PractisedQuestion(
                drill_id=drill.id,
                question=drill.question.text,
                topic=drill.topic,
                level=drill.level,
                start_score=original_score(drill) or attempt_score(drill.attempts[0]),
                best_score=best,
                tries=len(drill.attempts),
                last_at=drill.attempts[-1].answer.metadata.submitted_at,
            )
        )
    questions.sort(key=lambda q: q.last_at, reverse=True)
    questions.sort(key=lambda q: q.best_score - q.start_score, reverse=True)
    return PracticeProgress(
        questions=questions,
        tries=sum(q.tries for q in questions),
        improved=sum(1 for q in questions if q.best_score > q.start_score),
        strong=sum(1 for q in questions if q.best_score >= MASTERED_AT),
    )
