"""LLM drafts used by the planner, scoring and session tests."""

import itertools

from app.interview.planner import KeyPointDraft, QuestionDraft, QuestionsDraft, RubricDraft

_counter = itertools.count(1)


def question_draft(text: str | None = None, **overrides: object) -> QuestionDraft:
    n = next(_counter)
    data = {
        "text": text or f"Question number {n}: how does a hash map work?",
        "difficulty": 3,
        "dimensions": ["knowledge", "communication"],
        "rubric": RubricDraft(
            weak="Vague or wrong.",
            solid="Explains hashing and buckets.",
            excellent="Adds collisions and resizing.",
        ),
        "key_points": [
            KeyPointDraft(text="Hashing maps keys to buckets", core=True),
            KeyPointDraft(text="Collisions are handled", core=True),
            KeyPointDraft(text="Average O(1) lookups", core=False),
        ],
    }
    data.update(overrides)
    return QuestionDraft(**data)


def questions_draft(count: int, **overrides: object) -> QuestionsDraft:
    return QuestionsDraft(questions=[question_draft(**overrides) for _ in range(count)])


def questions_for_any_section(call: object) -> QuestionsDraft:
    """Answer a planner call with as many questions as it asks for, at the asked difficulties."""
    prompt = call.prompt  # type: ignore[attr-defined]
    count = int(prompt.split("- Write ")[1].split(" question")[0])
    difficulties = [int(d) for d in prompt.split("difficulties: ")[1].split("\n")[0].split(", ")]
    section = prompt.split("Section: ")[1].split("\n")[0]
    return QuestionsDraft(
        questions=[
            question_draft(
                text=f"{section} question {i + 1} #{next(_counter)}", difficulty=difficulties[i]
            )
            for i in range(count)
        ]
    )


def score_for_any_thread(score: int = 3, kp_status: str = "unprompted"):
    """A scorer answer that fits whatever thread it is asked about: it quotes the
    candidate's first answer and gives every asked dimension `score`."""
    from app.scoring.scorer import DimensionDraft, KeyPointCheck, ScoreDraft

    def answer(call: object) -> ScoreDraft:
        prompt = call.prompt  # type: ignore[attr-defined]
        ids = [line[2:].split(":")[0] for line in prompt.splitlines() if line.startswith("- k")]
        dims = prompt.split("Dimensions to score: ")[1].split("\n")[0].split(", ")
        quote = prompt.split("Candidate: ")[1].split("\n")[0]
        return ScoreDraft(
            key_points=[KeyPointCheck(key_point_id=i, status=kp_status) for i in ids],
            dimensions=[
                DimensionDraft(
                    dimension=d, evidence=[quote], reason="Fits the rubric.", score=score
                )
                for d in dims
            ],
            strengths=["Clear."],
            better_answer="A better answer.",
        )

    return answer
