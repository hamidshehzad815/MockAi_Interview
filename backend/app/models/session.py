"""A whole interview session: what is saved under `data/`."""

from enum import StrEnum
from typing import Self

from pydantic import Field, field_validator, model_validator

from app.models.common import AppModel, NonEmptyStr, UtcDatetime, new_id, utc_now
from app.models.plan import InterviewPlan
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

    def touch(self) -> None:
        """Mark the session as changed now."""
        self.updated_at = utc_now()
