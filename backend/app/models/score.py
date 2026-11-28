"""The score for one question thread.

These models only hold results. Scoring rules (such as "a 5 needs every core key point
unprompted, otherwise cap at 4") are applied by the scoring module before saving.
"""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from app.models.common import (
    AppModel,
    Band,
    NonEmptyStr,
    Score,
    ScoredDimension,
    UtcDatetime,
    utc_now,
)
from app.models.thread import QuestionThread


class KeyPointStatus(StrEnum):
    UNPROMPTED = "unprompted"  # the candidate brought it up without help
    PROMPTED = "prompted"  # only after a follow-up
    MISSING = "missing"


class KeyPointResult(AppModel):
    key_point_id: NonEmptyStr
    status: KeyPointStatus


class DimensionScore(AppModel):
    dimension: ScoredDimension  # confidence and integrity can't be scored
    score: Score
    # Quotes from the candidate's answers, so hidden from repr() like the answers themselves.
    evidence: list[NonEmptyStr] = Field(min_length=1, repr=False)
    reason: NonEmptyStr

    @property
    def band(self) -> Band:
        return Band.from_score(self.score)


class ThreadScore(AppModel):
    thread_id: NonEmptyStr
    question_id: NonEmptyStr
    dimension_scores: list[DimensionScore] = Field(min_length=1)
    key_points: list[KeyPointResult] = Field(min_length=1)
    strengths: list[NonEmptyStr] = Field(default_factory=list)
    gaps: list[NonEmptyStr] = Field(default_factory=list)
    better_answer: NonEmptyStr  # suggested stronger answer
    confidence_tips: list[NonEmptyStr] = Field(default_factory=list)  # feedback only, no score
    scored_at: UtcDatetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _no_duplicates(self) -> Self:
        dims = [d.dimension for d in self.dimension_scores]
        if len(set(dims)) != len(dims):
            raise ValueError("each dimension can be scored only once per thread")
        ids = [k.key_point_id for k in self.key_points]
        if len(set(ids)) != len(ids):
            raise ValueError("each key point can have only one result")
        return self

    def check_matches(self, thread: QuestionThread) -> None:
        """Raise `ValueError` if this score doesn't fit the thread it claims to score."""
        question = thread.question
        if self.thread_id != thread.id or self.question_id != question.id:
            raise ValueError("score belongs to a different thread or question")
        if {k.key_point_id for k in self.key_points} != {p.id for p in question.key_points}:
            raise ValueError("score must have exactly one result for each key point")
        if not {d.dimension for d in self.dimension_scores} <= set(question.dimensions):
            raise ValueError("score includes a dimension the question doesn't test")
        prompted = any(k.status is KeyPointStatus.PROMPTED for k in self.key_points)
        if prompted and not thread.follow_ups:
            raise ValueError("a key point can't be 'prompted' in a thread without follow-ups")

    def score_for(self, dimension: str) -> DimensionScore | None:
        return next((d for d in self.dimension_scores if d.dimension == dimension), None)
