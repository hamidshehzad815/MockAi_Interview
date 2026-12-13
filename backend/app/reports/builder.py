"""Build the report from a session: plain code, no LLM, so it's free and always the same.

- Number per dimension = the average of that dimension's scores across questions, with
  one decimal. Every question counts the same. The band is the band of that number.
- Overall score = the average of the dimension numbers ÷ 5 × 100 (3.6 / 5 ↔ 72).
- Number per question = the average of its dimension scores as a whole number; a half
  goes down, so a question never looks better than its parts.
- Each step uses the numbers as shown, so everything can be checked by hand.
- The warm-up isn't counted in the dimensions or the overall score (it's an easy
  opener), but it still gets its own feedback.
- If the final review is missing, the report is built from the scores alone and the
  top 3 come from the weakest dimensions and the most frequent gaps.
"""

from collections import Counter
from decimal import ROUND_HALF_DOWN, ROUND_HALF_UP, Decimal

from app.interview.outline import WARM_UP
from app.models import (
    SCORED_DIMENSIONS,
    AreaResult,
    Band,
    Comparison,
    Dimension,
    DimensionBand,
    DimensionResult,
    DimensionScore,
    Evidence,
    InterviewSetup,
    KeyPointStatus,
    Level,
    QuestionFeedback,
    QuestionThread,
    Report,
    Session,
    ThreadScore,
)
from app.models.common import DIMENSION_LABELS
from app.models.report import MAX_CONFIDENCE_TIPS, MAX_EVIDENCE
from app.topics import find_topic

# The order dimensions are shown in.
DIMENSION_ORDER = [d for d in Dimension if d in SCORED_DIMENSIONS]
QUOTES_PER_EVIDENCE = 2
LEVELS = list(Level)


def build_report(session: Session) -> Report:
    threads = [t for t in session.threads if t.answer is not None]
    planned = sum(s.question_count for s in session.plan.sections) if session.plan else 0
    review = session.review
    dimensions = _dimensions(session, threads)
    questions = [question_feedback(t, session.score_for(t.id)) for t in threads]
    top_three = list(review.top_three) if review and review.top_three else []
    return Report(
        session_id=session.id,
        topic=session.setup.topic,
        level=session.setup.level,
        judged_on=judged_on(session.setup),
        topic_tuned=find_topic(session.setup.topic) is not None,
        created_at=session.created_at,
        planned=planned,
        answered=len(threads),
        overall_score=overall_score(dimensions),
        overall_answers=sum(1 for t in threads if _counted(session, t) is not None),
        review_available=review is not None,
        summary=review.summary if review else None,
        dimensions=dimensions,
        questions=questions,
        areas=_areas(session),
        contradictions=list(review.contradictions) if review else [],
        recurring_gaps=list(review.recurring_gaps) if review else [],
        communication_habits=list(review.communication_habits) if review else [],
        your_questions=review.your_questions if review else None,
        confidence_tips=_confidence_tips(session, threads),
        top_three=top_three or fallback_top_three(dimensions, session, threads),
        notes=_notes(session, threads, planned),
    )


def judged_on(setup: InterviewSetup) -> list[str] | None:
    """The names of the chosen skills (None: everything)."""
    if setup.skills is None:
        return None
    return [DIMENSION_LABELS[d] for d in DIMENSION_ORDER if d in setup.skills]


# --- numbers -------------------------------------------------------------------------
# Decimal, because round() and floats would turn 3.25 into 3.2.


def dimension_score(scores: list[int]) -> float:
    """The average with one decimal (a half goes up): 3 and 4 → 3.5."""
    average = Decimal(sum(scores)) / len(scores)
    return float(average.quantize(Decimal("0.1"), ROUND_HALF_UP))


def question_score(scores: list[int]) -> int:
    """The average as a whole number (a half goes down): 4 and 5 → 4."""
    average = Decimal(sum(scores)) / len(scores)
    return int(average.quantize(Decimal("1"), ROUND_HALF_DOWN))


def overall_score(dimensions: list[DimensionResult]) -> int | None:
    """The average of the dimension numbers, out of 100."""
    if not dimensions:
        return None
    average = sum(Decimal(str(d.score)) for d in dimensions) / len(dimensions)
    return int((average * 20).quantize(Decimal("1"), ROUND_HALF_UP))


def _counted(session: Session, thread: QuestionThread) -> ThreadScore | None:
    """The thread's score if it counts toward the dimensions (not the warm-up)."""
    return None if thread.question.section == WARM_UP else session.score_for(thread.id)


# --- dimensions --------------------------------------------------------------------


def _dimensions(session: Session, threads: list[QuestionThread]) -> list[DimensionResult]:
    results = []
    for dimension in DIMENSION_ORDER:
        entries: list[tuple[QuestionThread, DimensionScore]] = []
        for thread in threads:
            score = _counted(session, thread)
            if score is None:
                continue
            item = score.score_for(dimension)
            if item is not None:
                entries.append((thread, item))
        if not entries:
            continue
        number = dimension_score([item.score for _, item in entries])
        results.append(
            DimensionResult(
                dimension=dimension,
                label=DIMENSION_LABELS[dimension],
                score=number,
                band=Band.from_average(number),
                question_count=len(entries),
                limited_evidence=len(entries) == 1,
                evidence=_evidence(entries),
            )
        )
    return results


def _evidence(entries: list[tuple[QuestionThread, DimensionScore]]) -> list[Evidence]:
    """Up to 3 answers: the lowest and the highest score first, so both sides show."""
    ordered = sorted(entries, key=lambda e: e[1].score)  # stable: interview order on ties
    picked = [ordered[0]]
    if len(ordered) > 1:
        picked.append(ordered[-1])
    picked += ordered[1:-1]
    return [
        Evidence(
            thread_id=thread.id,
            question=thread.question.text,
            score=item.score,
            band=item.band,
            quotes=item.evidence[:QUOTES_PER_EVIDENCE],
            reason=item.reason,
        )
        for thread, item in picked[:MAX_EVIDENCE]
    ]


# --- questions ---------------------------------------------------------------------


def question_feedback(thread: QuestionThread, score: ThreadScore | None) -> QuestionFeedback:
    question = thread.question
    durations = [a.metadata.duration_seconds for a in thread.answers]
    known = [d for d in durations if d is not None]
    base = {
        "thread_id": thread.id,
        "question": question.text,
        "section": question.section,
        "difficulty": question.difficulty,
        "follow_up_count": len(thread.follow_ups),
        "answer_seconds": round(sum(known), 1) if known else None,
        "counts_toward_bands": question.section != WARM_UP,
    }
    if score is None:
        return QuestionFeedback(**base, scored=False)

    texts = {p.id: p.text for p in question.key_points}
    core = {p.id for p in question.key_points if p.core}
    prompted = [texts[r.key_point_id] for r in score.key_points if r.status is _PROMPTED]
    missing = [
        texts[r.key_point_id]
        for r in score.key_points
        if r.status is _MISSING and r.key_point_id in core
    ]
    return QuestionFeedback(
        **base,
        scored=True,
        score=question_score([d.score for d in score.dimension_scores]),
        bands=[
            DimensionBand(
                dimension=d.dimension,
                label=DIMENSION_LABELS[d.dimension],
                score=d.score,
                band=d.band,
            )
            for d in score.dimension_scores
        ],
        strengths=score.strengths,
        gaps=score.gaps,
        prompted=prompted,
        prompted_note=prompted_note(prompted),
        missing=missing,
        better_answer=score.better_answer,
        confidence_tips=score.confidence_tips,
    )


_PROMPTED = KeyPointStatus.PROMPTED
_MISSING = KeyPointStatus.MISSING


def prompted_note(points: list[str]) -> str | None:
    """'You brought up "X" only after being asked; next time, mention it yourself.'"""
    if not points:
        return None
    quoted = [f'"{p.rstrip(".")}"' for p in points]
    joined = quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " and " + quoted[-1]
    pronoun = "it" if len(points) == 1 else "them"
    return f"You brought up {joined} only after being asked; next time, mention {pronoun} yourself."


# --- the rest ----------------------------------------------------------------------


def _areas(session: Session) -> list[AreaResult]:
    review = session.review
    if review is None:
        return []
    chosen = LEVELS.index(session.setup.level)
    results = []
    for area in review.area_levels:
        shown = LEVELS.index(area.level)
        compared = (
            Comparison.AT
            if shown == chosen
            else Comparison.ABOVE
            if shown > chosen
            else Comparison.BELOW
        )
        results.append(
            AreaResult(
                area=area.area,
                level=area.level,
                compared=compared,
                reason=area.reason,
                thread_ids=area.thread_ids,
            )
        )
    return results


def _norm(text: str) -> str:
    return " ".join(text.casefold().split()).rstrip(".")


def _unique(texts: list[str], limit: int) -> list[str]:
    seen: set[str] = set()
    result = []
    for text in texts:
        key = _norm(text)
        if key and key not in seen:
            seen.add(key)
            result.append(text)
    return result[:limit]


def _confidence_tips(session: Session, threads: list[QuestionThread]) -> list[str]:
    skills = session.setup.skills
    if skills is not None and Dimension.COMMUNICATION not in skills:
        return []  # about how answers come across, which wasn't chosen
    tips = list(session.review.confidence_tips) if session.review else []
    for thread in threads:
        score = session.score_for(thread.id)
        if score is not None:
            tips += score.confidence_tips
    return _unique(tips, MAX_CONFIDENCE_TIPS)


def fallback_top_three(
    dimensions: list[DimensionResult], session: Session, threads: list[QuestionThread]
) -> list[str]:
    """Without the review: the weakest dimensions first, then the most frequent gaps."""
    items: list[str] = []
    for result in sorted((d for d in dimensions if d.score < 3.5), key=lambda d: d.score):
        weakest = session.score_for(result.evidence[0].thread_id)
        gap = weakest.gaps[0] if weakest and weakest.gaps else None
        items.append(f"{result.label}: {gap}" if gap else f"Work on {result.label.lower()}.")
    gaps = Counter()
    first_seen: dict[str, str] = {}
    for thread in threads:
        score = session.score_for(thread.id)
        for gap in score.gaps if score else []:
            gaps[_norm(gap)] += 1
            first_seen.setdefault(_norm(gap), gap)
    used = " ".join(_norm(i) for i in items)
    for key, _ in gaps.most_common():
        if key not in used:
            items.append(first_seen[key])
    return _unique(items, 3)


def _notes(session: Session, threads: list[QuestionThread], planned: int) -> list[str]:
    if not threads:
        return ["No questions were answered, so there is nothing to report yet."]
    notes = []
    if len(threads) < planned:
        notes.append(
            f"{len(threads)} of the {planned} planned questions were answered, "
            "so this report is based on less evidence."
        )
    unscored = sum(1 for t in threads if session.score_for(t.id) is None)
    if unscored:
        what = (
            "answer couldn't be scored, so its"
            if unscored == 1
            else "answers couldn't be scored, so their"
        )
        notes.append(f"{unscored} {what} feedback is missing.")
    if session.review is None:
        notes.append(
            "The overall review couldn't be prepared, so the summary and the level per area "
            "are missing."
        )
    return notes
