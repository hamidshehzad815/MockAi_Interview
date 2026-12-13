"""The report shown after the interview.

Built from the session (scores + final review) when asked, never saved, so it can be
rebuilt if the report rules change. Every number and band comes with quotes from the
answers and says how many answers it is based on.
"""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from app.models.common import (
    AppModel,
    Band,
    Difficulty,
    Level,
    NonEmptyStr,
    Score,
    ScoredDimension,
    UtcDatetime,
)
from app.models.review import Contradiction, RecurringGap

MAX_CONFIDENCE_TIPS = 5
MAX_EVIDENCE = 3


class _Banded(AppModel):
    score: Score
    band: Band

    @model_validator(mode="after")
    def _band_matches_score(self) -> Self:
        if self.band is not Band.from_score(self.score):
            raise ValueError("band doesn't match the score")
        return self


class Evidence(_Banded):
    """Quotes from one answer, with the score that answer got for the dimension."""

    thread_id: NonEmptyStr
    question: NonEmptyStr
    quotes: list[NonEmptyStr] = Field(min_length=1, repr=False)
    reason: NonEmptyStr


class DimensionResult(AppModel):
    """One scored dimension over the whole interview."""

    dimension: ScoredDimension
    label: NonEmptyStr
    score: float = Field(ge=1, le=5)  # average of the question scores, one decimal
    band: Band  # always the band of `score`
    question_count: int = Field(ge=1)  # how many answers the score is based on
    limited_evidence: bool  # based on a single answer
    evidence: list[Evidence] = Field(min_length=1, max_length=MAX_EVIDENCE)

    @model_validator(mode="after")
    def _band_matches_score(self) -> Self:
        if self.band is not Band.from_average(self.score):
            raise ValueError("band doesn't match the score")
        return self


class DimensionBand(_Banded):
    dimension: ScoredDimension
    label: NonEmptyStr


class QuestionFeedback(AppModel):
    thread_id: NonEmptyStr
    question: NonEmptyStr
    section: NonEmptyStr
    difficulty: Difficulty
    follow_up_count: int = Field(ge=0)
    answer_seconds: float | None = Field(default=None, ge=0)  # main answer + follow-ups
    counts_toward_bands: bool  # False for the warm-up
    scored: bool
    score: Score | None = None  # average of `bands`, as a whole number; None if not scored
    bands: list[DimensionBand] = Field(default_factory=list)
    strengths: list[NonEmptyStr] = Field(default_factory=list)
    gaps: list[NonEmptyStr] = Field(default_factory=list)
    prompted: list[NonEmptyStr] = Field(default_factory=list)  # key points given after a follow-up
    prompted_note: NonEmptyStr | None = None
    missing: list[NonEmptyStr] = Field(default_factory=list)  # core key points never given
    better_answer: NonEmptyStr | None = None
    confidence_tips: list[NonEmptyStr] = Field(default_factory=list)


class Comparison(StrEnum):
    BELOW = "below"
    AT = "at"
    ABOVE = "above"


class AreaResult(AppModel):
    area: NonEmptyStr
    level: Level
    compared: Comparison  # with the level the candidate chose
    reason: NonEmptyStr
    thread_ids: list[NonEmptyStr] = Field(min_length=1)


class Report(AppModel):
    session_id: NonEmptyStr
    topic: NonEmptyStr
    level: Level
    # Names of the chosen skills; None: judged on everything.
    judged_on: list[NonEmptyStr] | None = None
    topic_tuned: bool  # False: not one of the tuned topics, so less tested
    created_at: UtcDatetime  # when the interview started
    planned: int = Field(ge=0)  # questions in the outline
    answered: int = Field(ge=0)
    # Average of the dimension scores ÷ 5 × 100; None if no dimension could be scored.
    overall_score: int | None = Field(default=None, ge=20, le=100)
    overall_answers: int = Field(default=0, ge=0)  # how many answers it is based on
    review_available: bool
    summary: NonEmptyStr | None = None
    dimensions: list[DimensionResult] = Field(default_factory=list)
    questions: list[QuestionFeedback] = Field(default_factory=list)
    areas: list[AreaResult] = Field(default_factory=list)
    contradictions: list[Contradiction] = Field(default_factory=list)
    recurring_gaps: list[RecurringGap] = Field(default_factory=list)
    communication_habits: list[NonEmptyStr] = Field(default_factory=list)
    your_questions: NonEmptyStr | None = None
    confidence_tips: list[NonEmptyStr] = Field(default_factory=list, max_length=MAX_CONFIDENCE_TIPS)
    top_three: list[NonEmptyStr] = Field(default_factory=list, max_length=3)
    notes: list[NonEmptyStr] = Field(default_factory=list)  # e.g. "ended early"
