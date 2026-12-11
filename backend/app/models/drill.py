"""A drill: one question practised as often as the candidate likes.

It holds its own copy of the question (and of the score it got in the interview), so it
keeps working when that interview is deleted.
"""

from enum import StrEnum
from typing import Self

from pydantic import Field, field_validator, model_validator

from app.models.answer import Answer
from app.models.common import (
    AppModel,
    Level,
    NonEmptyStr,
    Score,
    ScoredDimension,
    UtcDatetime,
    new_id,
    utc_now,
)
from app.models.question import Question
from app.models.score import ThreadScore
from app.models.setup import Topic
from app.models.thread import QuestionThread

# Bump when the saved format changes, and add a way to upgrade older files.
DRILL_SCHEMA_VERSION = 1


class DrillSource(StrEnum):
    INTERVIEW = "interview"  # a question from a past interview
    NEW = "new"  # written for this drill


class DrillAttempt(AppModel):
    id: NonEmptyStr = Field(default_factory=new_id)
    answer: Answer
    score: ThreadScore  # its `thread_id` is this attempt's id


class Drill(AppModel):
    schema_version: int = DRILL_SCHEMA_VERSION
    id: NonEmptyStr = Field(default_factory=new_id)
    created_at: UtcDatetime = Field(default_factory=utc_now)
    updated_at: UtcDatetime = Field(default_factory=utc_now)
    topic: Topic
    level: Level
    source: DrillSource
    session_id: NonEmptyStr | None = None  # the interview it came from (may be deleted since)
    question: Question
    # The scores the question got in the interview, to compare with.
    original_scores: dict[ScoredDimension, Score] = Field(default_factory=dict)
    attempts: list[DrillAttempt] = Field(default_factory=list)  # oldest first

    @field_validator("schema_version")
    @classmethod
    def _known_version(cls, value: int) -> int:
        if value != DRILL_SCHEMA_VERSION:
            raise ValueError(
                f"this drill was saved in format {value}; this version of the app reads "
                f"format {DRILL_SCHEMA_VERSION}"
            )
        return value

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError("updated_at can't be before created_at")
        if (self.source is DrillSource.INTERVIEW) != (self.session_id is not None):
            raise ValueError("only a drill from an interview has a session_id")
        ids = [a.id for a in self.attempts]
        if len(set(ids)) != len(ids):
            raise ValueError("attempt ids must be unique")
        for attempt in self.attempts:
            attempt.score.check_matches(self.thread(attempt.id, attempt.answer))
        return self

    def thread(self, attempt_id: str, answer: Answer) -> QuestionThread:
        """An attempt as a question thread without follow-ups: the unit that gets scored."""
        return QuestionThread(id=attempt_id, question=self.question, answer=answer)

    def add_attempt(self, attempt: DrillAttempt) -> None:
        """Add an attempt (checked; appending to the list directly would skip the checks)."""
        self.attempts = [*self.attempts, attempt]

    def touch(self) -> None:
        """Mark the drill as changed now."""
        self.updated_at = utc_now()
