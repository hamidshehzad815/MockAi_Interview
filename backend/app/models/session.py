"""A whole interview session: what is saved under `data/`."""

from enum import StrEnum
from typing import Self

from pydantic import Field, field_validator, model_validator

from app.models.common import AppModel, NonEmptyStr, UtcDatetime, new_id, utc_now
from app.models.plan import InterviewPlan
from app.models.review import FinalReview
from app.models.score import ThreadScore
from app.models.setup import InterviewSetup
from app.models.thread import QuestionThread

# Bump when the saved format changes, and add a way to upgrade older files.
SCHEMA_VERSION = 1


class SessionState(StrEnum):
    """Where the interview is. The session flow decides the moves."""

    PREPARING = "preparing"
    WARM_UP = "warm_up"
    QUESTION = "question"
    FOLLOW_UP = "follow_up"
    CANDIDATE_QUESTIONS = "candidate_questions"
    CLOSING = "closing"
    SCORING_FINAL = "scoring_final"
    REPORT = "report"


class Speaker(StrEnum):
    INTERVIEWER = "interviewer"
    CANDIDATE = "candidate"


class TranscriptEntry(AppModel):
    """One chat message, in the order shown to the user."""

    speaker: Speaker
    text: NonEmptyStr = Field(repr=False)  # may be an answer: hidden from repr()
    thread_id: NonEmptyStr | None = None  # the question thread it belongs to, if any
    at: UtcDatetime = Field(default_factory=utc_now)


class CandidateQuestion(AppModel):
    """A question the candidate asked at the end, and the interviewer's reply."""

    question: NonEmptyStr = Field(repr=False)
    reply: NonEmptyStr


MAX_DIFFICULTY_SHIFT = 2


class Session(AppModel):
    schema_version: int = SCHEMA_VERSION
    id: NonEmptyStr = Field(default_factory=new_id)
    created_at: UtcDatetime = Field(default_factory=utc_now)
    updated_at: UtcDatetime = Field(default_factory=utc_now)
    setup: InterviewSetup
    plan: InterviewPlan | None = None  # None while preparing
    state: SessionState = SessionState.PREPARING
    threads: list[QuestionThread] = Field(default_factory=list)
    scores: list[ThreadScore] = Field(default_factory=list)  # quiet: shown only in the report
    transcript: list[TranscriptEntry] = Field(default_factory=list)
    candidate_questions: list[CandidateQuestion] = Field(default_factory=list)
    current_thread_id: NonEmptyStr | None = None  # the thread being asked right now
    # Moves question difficulty up or down from each section's target (difficulty adjustment).
    difficulty_shift: int = Field(default=0, ge=-MAX_DIFFICULTY_SHIFT, le=MAX_DIFFICULTY_SHIFT)
    review: FinalReview | None = None  # written once after every answer is scored

    @field_validator("schema_version")
    @classmethod
    def _known_version(cls, value: int) -> int:
        if value != SCHEMA_VERSION:
            raise ValueError(
                f"this session was saved in format {value}; this version of the app reads "
                f"format {SCHEMA_VERSION}"
            )
        return value

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.updated_at < self.created_at:
            raise ValueError("updated_at can't be before created_at")
        if self.plan is None and (self.state is not SessionState.PREPARING or self.threads):
            raise ValueError("a session needs a plan before the interview starts")

        thread_ids = [t.id for t in self.threads]
        if len(set(thread_ids)) != len(thread_ids):
            raise ValueError("thread ids must be unique")
        if self.plan is not None:
            for thread in self.threads:
                if self.plan.question(thread.question.id) is None:
                    raise ValueError("a thread asks a question that isn't in the plan")

        if self.current_thread_id is not None and self.current_thread_id not in thread_ids:
            raise ValueError("the current thread isn't in the session")

        threads = {t.id: t for t in self.threads}
        scored: set[str] = set()
        for score in self.scores:
            thread = threads.get(score.thread_id)
            if thread is None:
                raise ValueError("a score refers to a thread that isn't in the session")
            if score.thread_id in scored:
                raise ValueError("a thread can have only one score")
            score.check_matches(thread)
            scored.add(score.thread_id)

        if self.review is not None and not self.review.thread_ids() <= set(threads):
            raise ValueError("the review refers to a thread that isn't in the session")
        return self

    def add_thread(self, thread: QuestionThread) -> None:
        """Add a thread (checked; appending to the list directly would skip the checks)."""
        self.threads = [*self.threads, thread]

    def add_score(self, score: ThreadScore) -> None:
        self.scores = [*self.scores, score]

    def thread(self, thread_id: str) -> QuestionThread | None:
        return next((t for t in self.threads if t.id == thread_id), None)

    def score_for(self, thread_id: str) -> ThreadScore | None:
        return next((s for s in self.scores if s.thread_id == thread_id), None)

    def say(self, speaker: Speaker, text: str, thread_id: str | None = None) -> TranscriptEntry:
        """Add a chat message (checked; appending to the list directly would skip the checks)."""
        entry = TranscriptEntry(speaker=speaker, text=text, thread_id=thread_id)
        self.transcript = [*self.transcript, entry]
        return entry

    def last_said_by(self, speaker: Speaker) -> TranscriptEntry | None:
        return next((e for e in reversed(self.transcript) if e.speaker is speaker), None)

    @property
    def current_thread(self) -> QuestionThread | None:
        return self.thread(self.current_thread_id) if self.current_thread_id else None

    def touch(self) -> None:
        """Mark the session as changed now."""
        self.updated_at = utc_now()
