"""A question thread: one main question, its answer and up to 2 follow-ups.

The thread is the unit that gets scored. It holds a full copy of the
question (with rubric and key points), so it can be scored on its own.
"""

from enum import StrEnum
from typing import Self

from pydantic import Field, model_validator

from app.models.answer import Answer
from app.models.common import AppModel, NonEmptyStr, UtcDatetime, new_id, utc_now
from app.models.question import Question

MAX_FOLLOW_UPS = 2


class FollowUpReason(StrEnum):
    MISSING_KEY_POINT = "missing_key_point"  # asks about a key point the answer left out
    DEPTH = "depth"  # asks for more detail on something the candidate said


class FollowUp(AppModel):
    id: NonEmptyStr = Field(default_factory=new_id)
    text: NonEmptyStr
    reason: FollowUpReason
    key_point_id: NonEmptyStr | None = None  # required when reason is missing_key_point
    answer: Answer | None = None  # None while waiting for the candidate
    asked_at: UtcDatetime = Field(default_factory=utc_now)

    @model_validator(mode="after")
    def _key_point_matches_reason(self) -> Self:
        if self.reason is FollowUpReason.MISSING_KEY_POINT and self.key_point_id is None:
            raise ValueError("a missing_key_point follow-up must say which key point")
        return self


class QuestionThread(AppModel):
    id: NonEmptyStr = Field(default_factory=new_id)
    question: Question
    answer: Answer | None = None  # None while waiting for the candidate
    follow_ups: list[FollowUp] = Field(default_factory=list, max_length=MAX_FOLLOW_UPS)

    @model_validator(mode="after")
    def _check_follow_ups(self) -> Self:
        if self.follow_ups and self.answer is None:
            raise ValueError("follow-ups come only after the main question is answered")
        for earlier in self.follow_ups[:-1]:
            if earlier.answer is None:
                raise ValueError("a follow-up comes only after the previous one is answered")
        ids = [f.id for f in self.follow_ups]
        if len(set(ids)) != len(ids):
            raise ValueError("follow-up ids must be unique")
        for follow_up in self.follow_ups:
            point_id = follow_up.key_point_id
            if point_id is not None and self.question.key_point(point_id) is None:
                raise ValueError("a follow-up refers to a key point the question doesn't have")
        return self

    def add_follow_up(self, follow_up: FollowUp) -> None:
        """Add a follow-up (checked; appending to the list directly would skip the checks)."""
        self.follow_ups = [*self.follow_ups, follow_up]

    @property
    def answers(self) -> list[Answer]:
        """All answers given so far, in order: main answer first, then follow-up answers."""
        given = [self.answer] + [f.answer for f in self.follow_ups]
        return [a for a in given if a is not None]
