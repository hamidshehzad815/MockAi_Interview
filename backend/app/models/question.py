"""A prepared question with its rubric and key points (written before any answer is seen)."""

from typing import Self

from pydantic import Field, model_validator

from app.models.common import (
    AppModel,
    Difficulty,
    NonEmptyStr,
    ScoredDimension,
    UtcDatetime,
    new_id,
    utc_now,
)


class KeyPoint(AppModel):
    id: NonEmptyStr = Field(default_factory=new_id)
    text: NonEmptyStr
    # Core points decide the top score: a 5 needs every core point given without prompting.
    core: bool = True


class Rubric(AppModel):
    """What a weak (1), solid (3) and excellent (5) answer looks like at the chosen level.

    2 and 4 fall between the anchors.
    """

    weak: NonEmptyStr
    solid: NonEmptyStr
    excellent: NonEmptyStr


class Question(AppModel):
    id: NonEmptyStr = Field(default_factory=new_id)
    text: NonEmptyStr
    section: NonEmptyStr  # e.g. "warm-up", "core skills", "behavioral"
    difficulty: Difficulty
    dimensions: list[ScoredDimension] = Field(min_length=1)
    rubric: Rubric
    key_points: list[KeyPoint] = Field(min_length=1)
    created_at: UtcDatetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _check_lists(self) -> Self:
        if len(set(self.dimensions)) != len(self.dimensions):
            raise ValueError("a dimension is listed more than once")
        ids = [point.id for point in self.key_points]
        if len(set(ids)) != len(ids):
            raise ValueError("key point ids must be unique")
        if not any(point.core for point in self.key_points):
            raise ValueError("at least one key point must be core")
        return self

    def key_point(self, point_id: str) -> KeyPoint | None:
        return next((p for p in self.key_points if p.id == point_id), None)
