"""The hand-scored answer set: sample answers with the scores a person expects.

One JSON file per topic in `backend/evals/hand_scored/`. Each file has a few questions
(with rubric and key points, like the planner writes them) and several answers per
question, each with the expected score (1–5) for every dimension the question tests.
Answers can include follow-ups, to check the "prompted" rule and the cap at 4.

`reviewed: false` marks expected scores that still need a person to confirm them.
"""

import json
from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from app.core.config import REPO_ROOT
from app.models import (
    Answer,
    AppModel,
    FollowUp,
    FollowUpReason,
    Level,
    Question,
    QuestionThread,
)
from app.models.common import NonEmptyStr, Score

DEFAULT_DIR = REPO_ROOT / "backend" / "evals" / "hand_scored"


class FollowUpItem(AppModel):
    text: NonEmptyStr
    key_point_id: NonEmptyStr | None = None  # None: a depth follow-up
    answer: NonEmptyStr


class AnswerItem(AppModel):
    id: NonEmptyStr
    answer: NonEmptyStr
    follow_ups: list[FollowUpItem] = Field(default_factory=list, max_length=2)
    expected: dict[str, Score]  # dimension → expected score
    reviewed: bool = False  # a person has confirmed the expected scores
    note: str | None = None  # why these scores


class QuestionItem(AppModel):
    level: Level
    question: Question
    answers: list[AnswerItem] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> Self:
        tested = {d.value for d in self.question.dimensions}
        for item in self.answers:
            if set(item.expected) != tested:
                raise ValueError(f"{item.id}: expected scores must cover exactly {sorted(tested)}")
            for follow_up in item.follow_ups:
                point = follow_up.key_point_id
                if point is not None and self.question.key_point(point) is None:
                    raise ValueError(f"{item.id}: unknown key point {point!r}")
        return self


class TopicSet(AppModel):
    topic: NonEmptyStr
    status: NonEmptyStr  # e.g. "draft: expected scores need review by a person"
    questions: list[QuestionItem] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> Self:
        ids = [a.id for q in self.questions for a in q.answers]
        if len(set(ids)) != len(ids):
            raise ValueError("answer ids must be unique within a topic")
        return self


def load_sets(folder: Path = DEFAULT_DIR) -> dict[str, TopicSet]:
    """Every topic file in `folder`, by file name (without `.json`)."""
    return {
        path.stem: TopicSet.model_validate(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(folder.glob("*.json"))
    }


def to_thread(item: QuestionItem, answer: AnswerItem) -> QuestionThread:
    """The answer as a question thread, ready for `score_thread`."""
    thread = QuestionThread(question=item.question, answer=Answer(text=answer.answer))
    for follow_up in answer.follow_ups:
        reason = (
            FollowUpReason.MISSING_KEY_POINT if follow_up.key_point_id else FollowUpReason.DEPTH
        )
        thread.add_follow_up(
            FollowUp(
                text=follow_up.text,
                reason=reason,
                key_point_id=follow_up.key_point_id,
                answer=Answer(text=follow_up.answer),
            )
        )
    return thread
