"""What the user chose before the interview."""

from typing import Annotated

from pydantic import Field, StringConstraints, field_validator

from app.models.common import AppModel, Dimension, Level, ScoredDimension
from app.models.profile import CandidateProfile, JobRequirements

Topic = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# Documents are limited to 50,000 characters before redaction; leave room for the markers.
MAX_DOCUMENT_CHARS = 60_000


class InterviewOptions(AppModel):
    """Realism settings for text answers; both off by default. Only the screen uses them."""

    soft_timer: bool = False  # show how long the current answer is taking (never cuts off)
    disable_paste: bool = False  # answers must be typed


class InterviewSetup(AppModel):
    level: Level
    topic: Topic  # any topic or role, e.g. "backend developer"

    # Already converted to Markdown and redacted (no name, email, phone...).
    # Never the original file. Hidden from repr() so it can't end up in logs.
    resume_markdown: str | None = Field(default=None, max_length=MAX_DOCUMENT_CHARS, repr=False)
    job_posting_markdown: str | None = Field(
        default=None, max_length=MAX_DOCUMENT_CHARS, repr=False
    )

    # Extracted from the redacted documents (None if not given or extraction failed).
    profile: CandidateProfile | None = Field(default=None, repr=False)
    job: JobRequirements | None = Field(default=None, repr=False)

    # The skills to ask about and judge; None means everything. Which ones a topic offers
    # is decided by the outline (interview/outline.py).
    skills: list[ScoredDimension] | None = Field(default=None, min_length=1)

    options: InterviewOptions = Field(default_factory=InterviewOptions)

    @field_validator("skills", mode="after")
    @classmethod
    def _fixed_order_no_repeats(
        cls, value: list[ScoredDimension] | None
    ) -> list[ScoredDimension] | None:
        return [d for d in Dimension if d in value] if value is not None else None

    @field_validator("resume_markdown", "job_posting_markdown", mode="before")
    @classmethod
    def _blank_is_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value
