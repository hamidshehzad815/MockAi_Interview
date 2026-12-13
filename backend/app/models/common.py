"""Shared types for all data models: levels, dimensions, bands, ids and timestamps."""

import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
)


class AppModel(BaseModel):
    """Base for every stored model.

    - unknown fields are rejected, so typos and stale data show up early
    - values are re-checked when a field is changed later
    - validation errors never include the input value (it may be an answer or a resume)
    - a rejected change is undone, so the model is never left in an invalid state
    """

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        hide_input_in_errors=True,
    )

    def __setattr__(self, name: str, value: Any) -> None:
        # Pydantic sets the new value before running whole-model checks and doesn't
        # undo it when they fail. Keep the old value and put it back on failure.
        if name not in type(self).model_fields:
            super().__setattr__(name, value)
            return
        old = self.__dict__[name]
        try:
            super().__setattr__(name, value)
        except ValidationError:
            self.__dict__[name] = old
            raise


NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Score = Annotated[int, Field(ge=1, le=5)]  # internal 1–5 scale, shown to users as a Band
Difficulty = Annotated[int, Field(ge=1, le=5)]  # within the chosen level


def new_id() -> str:
    """Short random id, e.g. 'a3f9c2e17b04'."""
    return uuid.uuid4().hex[:12]


def utc_now() -> datetime:
    return datetime.now(UTC)


def _to_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamp must include a time zone")
    return value.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_to_utc)]


class Level(StrEnum):
    BEGINNER = "beginner"
    INTERMEDIATE = "intermediate"
    ADVANCED = "advanced"


class Dimension(StrEnum):
    """The 8 evaluation dimensions."""

    KNOWLEDGE = "knowledge"  # role / topic knowledge
    PROBLEM_SOLVING = "problem_solving"
    COMMUNICATION = "communication"  # content only in version 1
    CONFIDENCE = "confidence"
    BEHAVIORAL = "behavioral"  # behavioral evidence (STAR etc.)
    COLLABORATION = "collaboration"  # collaboration and leadership, judged from stories
    MOTIVATION = "motivation"  # motivation and fit
    INTEGRITY = "integrity"  # professionalism and integrity


SCORED_DIMENSIONS: frozenset[Dimension] = frozenset(
    {
        Dimension.KNOWLEDGE,
        Dimension.PROBLEM_SOLVING,
        Dimension.COMMUNICATION,
        Dimension.BEHAVIORAL,
        Dimension.COLLABORATION,
        Dimension.MOTIVATION,
    }
)
FEEDBACK_ONLY_DIMENSIONS: frozenset[Dimension] = frozenset({Dimension.CONFIDENCE})
# Integrity is never scored: only contradictions are flagged (in the final review).
NEVER_SCORED_DIMENSIONS: frozenset[Dimension] = frozenset({Dimension.INTEGRITY})


# What the candidate sees.
DIMENSION_LABELS: dict[Dimension, str] = {
    Dimension.KNOWLEDGE: "Topic knowledge",
    Dimension.PROBLEM_SOLVING: "Problem solving",
    Dimension.COMMUNICATION: "Communication",
    Dimension.BEHAVIORAL: "Behavioral examples",
    Dimension.COLLABORATION: "Collaboration and leadership",
    Dimension.MOTIVATION: "Motivation and fit",
}


def require_scored(dimension: Dimension) -> Dimension:
    if dimension not in SCORED_DIMENSIONS:
        raise ValueError(f"'{dimension.value}' is not a scored dimension")
    return dimension


ScoredDimension = Annotated[Dimension, AfterValidator(require_scored)]


class Band(StrEnum):
    """What the user sees instead of a number."""

    WEAK = "weak"
    NEEDS_WORK = "needs_work"
    SOLID = "solid"
    STRONG = "strong"
    EXCELLENT = "excellent"

    @classmethod
    def from_score(cls, score: int) -> "Band":
        if not 1 <= score <= 5:
            raise ValueError(f"score must be 1–5, got {score}")
        return list(cls)[score - 1]

    @classmethod
    def from_average(cls, number: float) -> "Band":
        """The band of an average (1.0–5.0): the nearest whole score, .5 going up.

        Below 1.5 weak, below 2.5 needs work, below 3.5 solid, below 4.5 strong, else excellent.
        """
        if not 1 <= number <= 5:
            raise ValueError(f"score must be 1–5, got {number}")
        return list(cls)[int(number + 0.5) - 1]

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").capitalize()
