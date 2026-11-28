"""Score one question thread (main question + follow-ups) against its rubric.

Standalone: it needs only the thread and the level, so drill mode can reuse it.

One LLM call per thread with a strict structured answer: first the status of each key
point, then for each dimension the evidence quotes, the reason and only then the score.
The code then enforces the rules instead of trusting the model:
- only dimensions the question tests (never confidence or integrity)
- every evidence quote must really be in the candidate's answers
- "prompted" needs a follow-up to have been asked
- a 5 needs every core key point unprompted; otherwise the scores are capped at 4
"""

import asyncio
import logging
import re
import statistics
from collections import Counter

from pydantic import BaseModel

from app.llm import LLMError, LLMProvider
from app.models import (
    SCORED_DIMENSIONS,
    Dimension,
    DimensionScore,
    KeyPointResult,
    KeyPointStatus,
    Level,
    QuestionThread,
    ThreadScore,
)
from app.prompts import load_prompt

logger = logging.getLogger(__name__)

TEMPERATURE = 0.0
CAP_WHEN_PROMPTED = 4
MAX_RUNS = 5


class ScoringError(Exception):
    """A thread couldn't be scored. Safe to show; never contains answer text."""


# --- what the LLM fills in --------------------------------------------------------


class KeyPointCheck(BaseModel):
    key_point_id: str = ""
    status: str = ""  # unprompted / prompted / missing


class DimensionDraft(BaseModel):
    dimension: str = ""
    evidence: list[str] = []  # exact quotes, written before the score
    reason: str = ""
    score: int = 0


class ScoreDraft(BaseModel):
    key_points: list[KeyPointCheck] = []
    dimensions: list[DimensionDraft] = []
    strengths: list[str] = []
    gaps: list[str] = []
    better_answer: str = ""
    confidence_tips: list[str] = []


# --- scoring -------------------------------------------------------------------------


async def score_thread(
    thread: QuestionThread, level: Level | str, llm: LLMProvider, *, runs: int = 1
) -> ThreadScore:
    """Score the thread. `runs` > 1 scores it several times and takes the median."""
    if thread.answer is None:
        raise ScoringError("The question hasn't been answered yet")
    runs = max(1, min(MAX_RUNS, runs))
    prompt = build_prompt(thread, Level(level))
    system = load_prompt("score_thread")

    async def one_run() -> ScoreDraft:
        return await llm.generate_json(
            system=system, prompt=prompt, schema=ScoreDraft, temperature=TEMPERATURE
        )

    try:
        drafts = await asyncio.gather(*(one_run() for _ in range(runs)))
    except LLMError as exc:
        raise ScoringError(f"Could not score the answer: {exc}") from exc

    score = combine(thread, drafts)
    logger.debug(
        "scored thread=%s dimensions=%d runs=%d", thread.id, len(score.dimension_scores), runs
    )
    return score


def build_prompt(thread: QuestionThread, level: Level) -> str:
    question = thread.question
    key_points = "\n".join(
        f"- {p.id}: {p.text} ({'core' if p.core else 'extra'})" for p in question.key_points
    )
    return load_prompt("score_thread_input").format(
        level=level.value,
        question=question.text,
        weak=question.rubric.weak,
        solid=question.rubric.solid,
        excellent=question.rubric.excellent,
        key_points=key_points,
        dimensions=", ".join(d.value for d in question.dimensions),
        transcript=transcript(thread),
    )


def transcript(thread: QuestionThread) -> str:
    lines = [f"Interviewer: {thread.question.text}"]
    if thread.answer is not None:
        lines.append(f"Candidate: {thread.answer.text}")
    for n, follow_up in enumerate(thread.follow_ups, start=1):
        about = f", about {follow_up.key_point_id}" if follow_up.key_point_id else ""
        lines.append(f"Interviewer (follow-up {n}{about}): {follow_up.text}")
        if follow_up.answer is not None:
            lines.append(f"Candidate: {follow_up.answer.text}")
    return "\n".join(lines)


# --- rules ---------------------------------------------------------------------------

_STATUS_ORDER = [KeyPointStatus.UNPROMPTED, KeyPointStatus.PROMPTED, KeyPointStatus.MISSING]


def combine(thread: QuestionThread, drafts: list[ScoreDraft]) -> ThreadScore:
    """Turn one or more drafts into a ThreadScore that follows all the rules."""
    key_points = _key_point_results(thread, drafts)
    core_ids = {p.id for p in thread.question.key_points if p.core}
    capped = any(
        r.status is not KeyPointStatus.UNPROMPTED for r in key_points if r.key_point_id in core_ids
    )

    answers = " ".join(a.text for a in thread.answers)
    per_run = [_dimension_scores(thread, d, answers) for d in drafts]
    dimension_scores: list[DimensionScore] = []
    for dimension in thread.question.dimensions:
        candidates = [run[dimension] for run in per_run if dimension in run]
        if not candidates:
            continue
        median = statistics.median_low([c.score for c in candidates])
        chosen = next(c for c in candidates if c.score == median)
        if capped and chosen.score > CAP_WHEN_PROMPTED:
            chosen = chosen.model_copy(update={"score": CAP_WHEN_PROMPTED})
        dimension_scores.append(chosen)
    if not dimension_scores:
        raise ScoringError("No score could be backed by a quote from the answer")

    first = drafts[0]
    return ThreadScore(
        thread_id=thread.id,
        question_id=thread.question.id,
        dimension_scores=dimension_scores,
        key_points=key_points,
        strengths=_texts(first.strengths),
        gaps=_texts(first.gaps),
        better_answer=_text(first.better_answer)
        or f"A strong answer would: {thread.question.rubric.excellent}",
        confidence_tips=_texts(first.confidence_tips),
    )


def _key_point_results(thread: QuestionThread, drafts: list[ScoreDraft]) -> list[KeyPointResult]:
    has_follow_ups = bool(thread.follow_ups)
    results = []
    for point in thread.question.key_points:
        votes = []
        for draft in drafts:
            status = next(
                (_status(c.status) for c in draft.key_points if c.key_point_id.strip() == point.id),
                KeyPointStatus.MISSING,  # not mentioned by the model: treat as missing
            )
            if status is KeyPointStatus.PROMPTED and not has_follow_ups:
                status = KeyPointStatus.UNPROMPTED  # it was said, and nobody prompted it
            votes.append(status)
        counts = Counter(votes)
        best = max(counts.values())
        # most votes; on a tie, the less favourable status
        status = max((s for s in counts if counts[s] == best), key=_STATUS_ORDER.index)
        results.append(KeyPointResult(key_point_id=point.id, status=status))
    return results


def _status(value: str) -> KeyPointStatus:
    try:
        return KeyPointStatus(value.strip().lower())
    except ValueError:
        return KeyPointStatus.MISSING


def _dimension_scores(
    thread: QuestionThread, draft: ScoreDraft, answers: str
) -> dict[Dimension, DimensionScore]:
    tested = set(thread.question.dimensions) & SCORED_DIMENSIONS
    result: dict[Dimension, DimensionScore] = {}
    for item in draft.dimensions:
        try:
            dimension = Dimension(item.dimension.strip().lower())
        except ValueError:
            continue
        if dimension not in tested or dimension in result or not 1 <= item.score <= 5:
            continue
        quotes = [q for q in (_text(e) for e in item.evidence) if q and quote_in(q, answers)]
        reason = _text(item.reason)
        if not quotes or not reason:
            continue
        result[dimension] = DimensionScore(
            dimension=dimension,
            score=item.score,
            evidence=list(dict.fromkeys(quotes)),
            reason=reason,
        )
    return result


_QUOTE_CHARS = "\"'“”‘’`«»"


def _norm(text: str) -> str:
    return " ".join(text.casefold().split())


def quote_in(quote: str, answers: str) -> bool:
    """True if the quote is in the answers (ignoring spacing, capitals, quote marks; "..." ok)."""
    haystack = _norm(answers)
    parts = [
        p.strip(_QUOTE_CHARS + " .,;:") for p in re.split(r"\.\.\.|…", quote.strip(_QUOTE_CHARS))
    ]
    parts = [_norm(p) for p in parts if p.strip()]
    return bool(parts) and all(len(p) >= 3 and p in haystack for p in parts)


def _text(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


def _texts(values: list[str], limit: int = 8) -> list[str]:
    return [t for t in dict.fromkeys(_text(v) for v in values) if t][:limit]
