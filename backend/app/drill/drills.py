"""What drill mode does, without HTTP.

- A drill comes from a question of a finished interview, or from a new question written
  for a topic and level (with its rubric, before any answer, like in an interview).
- Each attempt is scored right away against that rubric, by the same scorer as the
  interviews. There are no follow-ups, so nothing can be "prompted"; a missing core key
  point still caps the score at 4.
- Every question has at most one drill: starting it again continues the same one.
"""

import logging
from dataclasses import dataclass
from datetime import datetime

from app.interview.errors import InvalidMove, PlanningError
from app.interview.outline import BEHAVIORAL, WARM_UP, build_outline
from app.interview.planner import generate_section
from app.llm import LLMError, LLMProvider
from app.models import (
    Answer,
    AnswerMetadata,
    Drill,
    DrillAttempt,
    DrillSource,
    InterviewPlan,
    InterviewSetup,
    Level,
    Session,
    SessionState,
    ThreadScore,
    new_id,
)
from app.reports import question_score
from app.scoring import score_thread
from app.storage import DrillStore, SessionStore

logger = logging.getLogger(__name__)

WEAK_UP_TO = 3  # out of 5: a question with this score or lower is worth practising
MASTERED_AT = 4  # a drill that reached this leaves the list of weak questions
MIN_WORDS = 3  # shorter answers have nothing the scorer could quote
NEW_QUESTION_TRIES = 2


class AnswerTooShort(Exception):
    """The answer has too little in it to score. Safe to show."""


@dataclass(frozen=True)
class WeakQuestion:
    session_id: str
    thread_id: str
    topic: str
    level: Level
    question: str
    section: str
    score: int  # in the interview, out of 5
    answered_at: datetime
    drill_id: str | None  # already being practised
    best_score: int | None  # in that drill


# --- scores ------------------------------------------------------------------------------


def _number(score: ThreadScore) -> int:
    return question_score([d.score for d in score.dimension_scores])


def attempt_score(attempt: DrillAttempt) -> int:
    return _number(attempt.score)


def best_score(drill: Drill) -> int | None:
    return max((attempt_score(a) for a in drill.attempts), default=None)


def original_score(drill: Drill) -> int | None:
    """What the question got in the interview (None for a new question)."""
    return question_score(list(drill.original_scores.values())) if drill.original_scores else None


# --- finding and starting ------------------------------------------------------------------


def weak_questions(sessions: list[Session], drills: list[Drill]) -> list[WeakQuestion]:
    """Questions from finished interviews worth practising: lowest score first, then newest.

    Left out: the warm-up, answers that couldn't be scored, and questions already
    mastered in a drill.
    """
    by_question = {d.question.id: d for d in drills}
    found = []
    for session in sessions:
        if session.state is not SessionState.REPORT:
            continue  # scores stay hidden until the interview is finished
        for thread in session.threads:
            score = session.score_for(thread.id)
            if score is None or thread.answer is None or thread.question.section == WARM_UP:
                continue
            drill = by_question.get(thread.question.id)
            best = best_score(drill) if drill else None
            if _number(score) > WEAK_UP_TO or (best is not None and best >= MASTERED_AT):
                continue
            found.append(
                WeakQuestion(
                    session_id=session.id,
                    thread_id=thread.id,
                    topic=session.setup.topic,
                    level=session.setup.level,
                    question=thread.question.text,
                    section=thread.question.section,
                    score=_number(score),
                    answered_at=thread.answer.metadata.submitted_at,
                    drill_id=drill.id if drill else None,
                    best_score=best,
                )
            )
    found.sort(key=lambda q: q.answered_at, reverse=True)
    return sorted(found, key=lambda q: q.score)


def start_from_interview(session: Session, thread_id: str, drills: DrillStore) -> Drill | None:
    """Practise a question of a finished interview (any of them, not only weak ones).

    None if the interview has no such answered question.
    """
    if session.state is not SessionState.REPORT:
        raise InvalidMove("You can practise its questions once the interview is finished")
    thread = session.thread(thread_id)
    if thread is None or thread.answer is None:
        return None
    existing = drills.for_question(thread.question.id)
    if existing is not None:
        return existing
    score = session.score_for(thread_id)
    drill = Drill(
        topic=session.setup.topic,
        level=session.setup.level,
        source=DrillSource.INTERVIEW,
        session_id=session.id,
        question=thread.question,
        original_scores={d.dimension: d.score for d in score.dimension_scores} if score else {},
    )
    drills.save(drill)
    return drill


async def new_question_drill(
    topic: str,
    level: Level,
    llm: LLMProvider,
    *,
    sessions: SessionStore,
    drills: DrillStore,
    behavioral: bool = False,
) -> Drill:
    """Write one new question (with its rubric) and start a drill with it.

    `behavioral`: about past situations instead of the topic's core skills. Topics that
    are behavioral themselves always get that. Raises `PlanningError` if it can't be written.
    """
    setup = InterviewSetup(level=level, topic=topic)
    outline = {s.name: s for s in build_outline(setup).sections if s.name != WARM_UP}
    first = next(iter(outline.values()))  # core skills, or behavioral for a behavioral topic
    section = (outline[BEHAVIORAL] if behavioral else first).model_copy(
        update={"question_count": 1}
    )
    folded = setup.topic.casefold()
    drilled = [d.question.text for d in drills.load_all() if d.topic.casefold() == folded]
    avoid = [*drilled, *sessions.past_questions(setup.topic, level)]

    for attempt in range(NEW_QUESTION_TRIES):
        try:
            plan = InterviewPlan(sections=[section])
            [question, *_] = await generate_section(setup, plan, section.name, llm, avoid=avoid)
            break
        except PlanningError as exc:
            logger.warning("new drill question failed: %s", type(exc.__cause__ or exc).__name__)
            # The provider already retried its own errors; only unusable questions get
            # a second try.
            if isinstance(exc.__cause__, LLMError) or attempt == NEW_QUESTION_TRIES - 1:
                raise
    drill = Drill(topic=setup.topic, level=level, source=DrillSource.NEW, question=question)
    drills.save(drill)
    return drill


# --- answering ---------------------------------------------------------------------------


async def add_attempt(
    drill: Drill,
    text: str,
    llm: LLMProvider,
    drills: DrillStore,
    *,
    seconds: float | None = None,
    runs: int = 1,
) -> DrillAttempt:
    """Score an answer and save the attempt.

    Nothing is saved when it can't be scored (`ScoringError`), so it can be sent again.
    """
    if len(text.split()) < MIN_WORDS:
        raise AnswerTooShort("Write at least a sentence, so there is something to score.")
    attempt_id = new_id()
    answer = Answer(text=text, metadata=AnswerMetadata(duration_seconds=seconds))
    score = await score_thread(drill.thread(attempt_id, answer), drill.level, llm, runs=runs)
    attempt = DrillAttempt(id=attempt_id, answer=answer, score=score)
    drill.add_attempt(attempt)
    drills.save(drill)
    return attempt
