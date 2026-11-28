"""A candidate's answer: text plus optional metadata.

Scoring only uses the text, so it doesn't matter how the answer was entered.
Voice details (timestamps, filler words) will be added to the metadata later.
"""

from enum import StrEnum
from typing import Annotated

from pydantic import Field, StringConstraints

from app.models.common import AppModel, UtcDatetime, utc_now

AnswerText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class InputMethod(StrEnum):
    TEXT = "text"
    VOICE = "voice"  # later


class AnswerMetadata(AppModel):
    input_method: InputMethod = InputMethod.TEXT
    duration_seconds: float | None = Field(default=None, ge=0)  # time taken to answer
    submitted_at: UtcDatetime = Field(default_factory=utc_now)


class Answer(AppModel):
    text: AnswerText = Field(repr=False)  # hidden from repr() so it can't end up in logs
    metadata: AnswerMetadata = Field(default_factory=AnswerMetadata)
