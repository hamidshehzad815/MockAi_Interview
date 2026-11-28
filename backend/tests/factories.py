"""Example data shared by the model tests."""

from typing import Any

from app.models import (
    Answer,
    FollowUp,
    InterviewPlan,
    InterviewSetup,
    Question,
    QuestionThread,
    Session,
    ThreadScore,
)

PRIVATE_TEXT = "Jane worked at Acme and left because of her manager"


def question_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": "q1",
        "text": "What is the difference between a list and a tuple in Python?",
        "section": "core skills",
        "difficulty": 2,
        "dimensions": ["knowledge", "communication"],
        "rubric": {
            "weak": "Wrong or no difference given.",
            "solid": "Says lists are mutable and tuples are not.",
            "excellent": "Mutability plus when to use each, with an example.",
        },
        "key_points": [
            {"id": "kp1", "text": "Lists are mutable, tuples are immutable"},
            {"id": "kp2", "text": "Tuples can be dict keys", "core": False},
        ],
    }
    data.update(overrides)
    return data


def make_thread(*, follow_ups: int = 1) -> QuestionThread:
    """An answered thread with `follow_ups` answered follow-ups."""
    thread = QuestionThread(
        id="t1",
        question=Question(**question_data()),
        answer=Answer(text="Lists can change and tuples can't."),
    )
    for n in range(follow_ups):
        thread.add_follow_up(
            FollowUp(
                text="Can a tuple be used as a dictionary key?",
                reason="missing_key_point",
                key_point_id="kp2",
                answer=Answer(text=f"Yes, because it is immutable ({n})."),
            )
        )
    return thread


def score_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "thread_id": "t1",
        "question_id": "q1",
        "dimension_scores": [
            {
                "dimension": "knowledge",
                "score": 4,
                "evidence": ["Lists can change and tuples can't."],
                "reason": "Correct core point; dict keys only after prompting.",
            }
        ],
        "key_points": [
            {"key_point_id": "kp1", "status": "unprompted"},
            {"key_point_id": "kp2", "status": "prompted"},
        ],
        "strengths": ["Gave the main difference straight away."],
        "gaps": ["Didn't mention when to use each."],
        "better_answer": "Lists are mutable, tuples aren't; use tuples for fixed data...",
    }
    data.update(overrides)
    return data


def plan_data(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "sections": [
            {
                "name": "warm-up",
                "dimensions": ["communication"],
                "difficulty": 1,
                "question_count": 1,
            },
            {
                "name": "core skills",
                "dimensions": ["knowledge", "problem_solving"],
                "difficulty": 3,
                "question_count": 3,
            },
        ],
        "questions": [question_data()],
    }
    data.update(overrides)
    return data


def make_session(topic: str = "python developer", level: str = "beginner") -> Session:
    """A started session with one answered thread (one follow-up) and its score."""
    session = Session(
        setup=InterviewSetup(level=level, topic=topic, resume_markdown=PRIVATE_TEXT),
        plan=InterviewPlan(**plan_data()),
        state="question",
    )
    session.add_thread(make_thread(follow_ups=1))
    session.add_score(ThreadScore(**score_data()))
    return session
