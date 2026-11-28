"""The interview plan: an outline of sections and a pool of prepared questions."""

from typing import Self

from pydantic import Field, model_validator

from app.models.common import AppModel, Difficulty, NonEmptyStr, ScoredDimension
from app.models.question import Question


class PlanSection(AppModel):
    name: NonEmptyStr  # e.g. "warm-up", "core skills", "behavioral"
    dimensions: list[ScoredDimension] = Field(min_length=1)  # what this section covers
    difficulty: Difficulty  # target difficulty; the sections in order form the difficulty curve
    question_count: int = Field(ge=1, le=10)


class InterviewPlan(AppModel):
    sections: list[PlanSection] = Field(min_length=1)
    # Filled in while the interview runs: the first question is prepared right away,
    # the rest in the background.
    questions: list[Question] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> Self:
        names = [s.name for s in self.sections]
        if len(set(names)) != len(names):
            raise ValueError("section names must be unique")
        ids = [q.id for q in self.questions]
        if len(set(ids)) != len(ids):
            raise ValueError("question ids must be unique")
        if any(q.section not in names for q in self.questions):
            raise ValueError("a question belongs to a section that isn't in the plan")
        return self

    def add_question(self, question: Question) -> None:
        """Add a question (checked; appending to the list directly would skip the checks)."""
        self.questions = [*self.questions, question]

    def question(self, question_id: str) -> Question | None:
        return next((q for q in self.questions if q.id == question_id), None)
