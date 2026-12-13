"""The final review: one LLM call across the whole interview, after every answer is scored.

It finds what a single question can't show: contradictions, recurring gaps, habits, the
level in each area of the topic, and the top 3 things to work on. The code checks the
result instead of trusting the model:
- contradiction quotes must really be in the answers (or the redacted resume)
- every question it mentions must be one that was answered
- a recurring gap must show up in at least two answers
- an area's level is at most one level above the chosen level (the questions never
  went higher, so they can't show more)
"""

import logging
import re

from pydantic import BaseModel

from app.interview.outline import skill_names
from app.llm import LLMError, LLMProvider
from app.models import (
    AreaEstimate,
    Contradiction,
    Dimension,
    FinalReview,
    Level,
    QuestionThread,
    RecurringGap,
    Session,
)
from app.prompts import load_prompt
from app.scoring.scorer import quote_in
from app.scoring.scorer import transcript as thread_transcript

logger = logging.getLogger(__name__)

TEMPERATURE = 0.0
MAX_RESUME_CHARS = 12_000
MAX_CONTRADICTIONS = 3
MAX_GAPS = 4
MAX_HABITS = 4
MAX_AREAS = 5
MAX_TIPS = 4
RESUME = "resume"
LEVELS = list(Level)


class ReviewError(Exception):
    """The final review couldn't be written. Safe to show; never contains answer text."""


# --- what the LLM fills in --------------------------------------------------------


class ContradictionDraft(BaseModel):
    first_quote: str = ""
    first_question: str = ""
    second_quote: str = ""
    second_question: str = ""  # a label, or "resume"
    note: str = ""


class GapDraft(BaseModel):
    gap: str = ""
    questions: list[str] = []


class AreaDraft(BaseModel):
    area: str = ""
    level: str = ""
    questions: list[str] = []
    reason: str = ""


class ReviewDraft(BaseModel):
    summary: str = ""
    contradictions: list[ContradictionDraft] = []
    recurring_gaps: list[GapDraft] = []
    communication_habits: list[str] = []
    area_levels: list[AreaDraft] = []
    your_questions: str = ""
    confidence_tips: list[str] = []
    top_three: list[str] = []


# --- the review ------------------------------------------------------------------


def answered_threads(session: Session) -> list[QuestionThread]:
    return [t for t in session.threads if t.answer is not None]


async def review_interview(session: Session, llm: LLMProvider) -> FinalReview:
    """Review the answered questions of `session`. Raises `ReviewError` if it can't."""
    threads = answered_threads(session)
    if not threads:
        raise ReviewError("No question was answered, so there is nothing to review")
    labels = {f"Q{n}": t for n, t in enumerate(threads, start=1)}
    try:
        draft = await llm.generate_json(
            system=load_prompt("final_review"),
            prompt=build_prompt(session, labels),
            schema=ReviewDraft,
            temperature=TEMPERATURE,
        )
    except LLMError as exc:
        raise ReviewError(f"Could not write the final review: {exc}") from exc
    review = from_draft(draft, session, labels)
    logger.debug(
        "final review threads=%d contradictions=%d areas=%d",
        len(threads),
        len(review.contradictions),
        len(review.area_levels),
    )
    return review


def build_prompt(session: Session, labels: dict[str, QuestionThread]) -> str:
    setup = session.setup
    resume = (setup.resume_markdown or "").strip()
    if len(resume) > MAX_RESUME_CHARS:
        resume = resume[:MAX_RESUME_CHARS] + "\n[…]"
    asked = session.candidate_questions
    return load_prompt("final_review_input").format(
        level=setup.level.value,
        topic=setup.topic,
        focus=f"only {skill_names(setup.skills)}" if setup.skills else "everything",
        job=setup.job.model_dump_json(exclude_none=True) if setup.job else "(none)",
        resume=resume or "(none)",
        questions="\n\n".join(
            _question_block(label, thread, session) for label, thread in labels.items()
        ),
        candidate_questions="\n".join(f"- {q.question}" for q in asked) or "(none asked)",
    )


def _question_block(label: str, thread: QuestionThread, session: Session) -> str:
    question = thread.question
    lines = [
        f"## {label} (section: {question.section}, difficulty {question.difficulty})",
        thread_transcript(thread),
    ]
    score = session.score_for(thread.id)
    if score is None:
        lines.append("(not scored)")
        return "\n".join(lines)
    by_status: dict[str, list[str]] = {}
    for result in score.key_points:
        point = question.key_point(result.key_point_id)
        if point is not None:
            by_status.setdefault(result.status.value, []).append(point.text)
    for status in ("unprompted", "prompted", "missing"):
        if by_status.get(status):
            lines.append(f"Key points {status}: " + "; ".join(by_status[status]))
    for item in score.dimension_scores:
        lines.append(
            f"Score {item.dimension.value}: {item.score} ({item.band.label}). {item.reason}"
        )
    return "\n".join(lines)


# --- rules ---------------------------------------------------------------------------


def from_draft(
    draft: ReviewDraft, session: Session, labels: dict[str, QuestionThread]
) -> FinalReview:
    """Turn the LLM's draft into a FinalReview that follows all the rules."""
    summary = _text(draft.summary)
    if summary is None:
        raise ReviewError("The final review came back without a summary")
    skills = session.setup.skills  # None: everything. Otherwise nothing else is judged.
    communication = skills is None or Dimension.COMMUNICATION in skills
    motivation = skills is None or Dimension.MOTIVATION in skills
    return FinalReview(
        summary=summary,
        contradictions=_contradictions(draft, session, labels) if skills is None else [],
        recurring_gaps=_gaps(draft, labels),
        communication_habits=(
            _texts(draft.communication_habits, MAX_HABITS) if communication else []
        ),
        area_levels=_areas(draft, session.setup.level, labels),
        your_questions=_text(draft.your_questions) if motivation else None,
        confidence_tips=_texts(draft.confidence_tips, MAX_TIPS) if communication else [],
        top_three=_texts(draft.top_three, 3),
    )


def _thread_ids(names: list[str], labels: dict[str, QuestionThread]) -> list[str]:
    ids = [labels[n].id for n in (_label(n) for n in names) if n in labels]
    return list(dict.fromkeys(ids))


_LABEL = re.compile(r"^\s*q(?:uestion)?\s*(\d+)\s*$", re.IGNORECASE)


def _label(name: str) -> str:
    """'Q2', 'q2', 'Question 2' → 'Q2'."""
    match = _LABEL.match(name)
    return f"Q{int(match.group(1))}" if match else name.strip()


def _answers(thread: QuestionThread) -> str:
    return " ".join(a.text for a in thread.answers)


def _find_quote(
    quote: str, named: str, labels: dict[str, QuestionThread], *, exclude: str | None = None
) -> str | None:
    """The id of the answered thread that has the quote: the named one first, then any."""
    first = labels.get(_label(named))
    candidates = ([first] if first else []) + list(labels.values())
    for thread in candidates:
        if thread.id != exclude and quote_in(quote, _answers(thread)):
            return thread.id
    return None


def _contradictions(
    draft: ReviewDraft, session: Session, labels: dict[str, QuestionThread]
) -> list[Contradiction]:
    resume = session.setup.resume_markdown or ""
    result: list[Contradiction] = []
    for item in draft.contradictions:
        first, second, note = _text(item.first_quote), _text(item.second_quote), _text(item.note)
        if not (first and second and note):
            continue
        first_id = _find_quote(first, item.first_question, labels)
        if first_id is None:
            continue
        if item.second_question.strip().lower() == RESUME:
            if not quote_in(second, resume):
                continue
            second_id = None
        else:
            second_id = _find_quote(second, item.second_question, labels, exclude=first_id)
            if second_id is None:
                continue
        result.append(
            Contradiction(
                first_quote=first,
                first_thread_id=first_id,
                second_quote=second,
                second_thread_id=second_id,
                note=note,
            )
        )
    return result[:MAX_CONTRADICTIONS]


def _gaps(draft: ReviewDraft, labels: dict[str, QuestionThread]) -> list[RecurringGap]:
    result = []
    for item in draft.recurring_gaps:
        gap, ids = _text(item.gap), _thread_ids(item.questions, labels)
        if gap and len(ids) >= 2:  # "recurring" means at least two answers
            result.append(RecurringGap(gap=gap, thread_ids=ids))
    return result[:MAX_GAPS]


def highest_level_shown(chosen: Level) -> Level:
    """Questions at the chosen level can show at most one level more."""
    return LEVELS[min(len(LEVELS) - 1, LEVELS.index(chosen) + 1)]


def _areas(
    draft: ReviewDraft, chosen: Level, labels: dict[str, QuestionThread]
) -> list[AreaEstimate]:
    ceiling = LEVELS.index(highest_level_shown(chosen))
    result = []
    for item in draft.area_levels:
        area, reason, ids = (
            _text(item.area),
            _text(item.reason),
            _thread_ids(item.questions, labels),
        )
        try:
            level = Level(item.level.strip().lower())
        except ValueError:
            continue
        if not (area and reason and ids):
            continue
        level = LEVELS[min(LEVELS.index(level), ceiling)]
        result.append(AreaEstimate(area=area, level=level, thread_ids=ids, reason=reason))
    return result[:MAX_AREAS]


def _text(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def _texts(values: list[str], limit: int) -> list[str]:
    return [t for t in dict.fromkeys(_text(v) for v in values) if t][:limit]
