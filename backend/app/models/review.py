"""The final review: what only shows up when looking across the whole interview.

Written once after every question is scored, and saved in the session. Like the scores,
these models only hold results; the review module checks quotes and limits first.
"""

from pydantic import Field

from app.models.common import AppModel, Level, NonEmptyStr, UtcDatetime, utc_now


class Contradiction(AppModel):
    """Two things the candidate said that don't fit together. Flagged, never scored."""

    first_quote: NonEmptyStr = Field(repr=False)  # from an answer
    first_thread_id: NonEmptyStr
    second_quote: NonEmptyStr = Field(repr=False)  # from another answer or the resume
    second_thread_id: NonEmptyStr | None = None  # None: the quote is from the resume
    note: NonEmptyStr  # neutral: what to make consistent

    @property
    def from_resume(self) -> bool:
        return self.second_thread_id is None

    @property
    def thread_ids(self) -> list[str]:
        return [i for i in (self.first_thread_id, self.second_thread_id) if i is not None]


class RecurringGap(AppModel):
    """Something missing in more than one answer, e.g. "never gives numbers"."""

    gap: NonEmptyStr
    thread_ids: list[NonEmptyStr] = Field(min_length=1)


class AreaEstimate(AppModel):
    """The estimated level in one area of the topic, e.g. intermediate on hooks."""

    area: NonEmptyStr
    level: Level
    thread_ids: list[NonEmptyStr] = Field(min_length=1)  # the answers it is based on
    reason: NonEmptyStr


class FinalReview(AppModel):
    summary: NonEmptyStr  # 3–5 sentences, honest and encouraging
    contradictions: list[Contradiction] = Field(default_factory=list)
    recurring_gaps: list[RecurringGap] = Field(default_factory=list)
    communication_habits: list[NonEmptyStr] = Field(default_factory=list)
    area_levels: list[AreaEstimate] = Field(default_factory=list)
    your_questions: NonEmptyStr | None = None  # feedback on the candidate's own questions
    confidence_tips: list[NonEmptyStr] = Field(default_factory=list)  # feedback only
    top_three: list[NonEmptyStr] = Field(default_factory=list, max_length=3)
    reviewed_at: UtcDatetime = Field(default_factory=utc_now)

    def thread_ids(self) -> set[str]:
        """Every thread the review refers to."""
        ids: set[str] = set()
        for item in self.contradictions:
            ids.update(item.thread_ids)
        for gap in self.recurring_gaps:
            ids.update(gap.thread_ids)
        for area in self.area_levels:
            ids.update(area.thread_ids)
        return ids
