"""Progress over interviews and practice (plain code; the API part uses a scripted LLM)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from api_client import api_client
from factories import plan_data, question_data, score_data

from app.models import (
    Answer,
    AnswerMetadata,
    Drill,
    DrillAttempt,
    InterviewPlan,
    InterviewSetup,
    Question,
    QuestionThread,
    Session,
    ThreadScore,
)
from app.progress import build_progress

DAY_0 = datetime(2026, 12, 1, 9, tzinfo=UTC)


def interview(
    day: int, *, topic: str = "Backend developer", level: str = "beginner", state: str = "report",
    **scores: int,
) -> Session:  # fmt: skip
    """A finished interview with one answered core question that got `scores`."""
    question = question_data(dimensions=list(scores) or ["knowledge"])
    at = DAY_0 + timedelta(days=day)
    session = Session(
        id=f"{day:012x}",
        created_at=at,
        updated_at=at,
        setup=InterviewSetup(level=level, topic=topic),
        plan=InterviewPlan(**plan_data(questions=[question])),
        state=state,
    )
    session.add_thread(
        QuestionThread(id="t1", question=Question(**question), answer=Answer(text="An answer."))
    )
    if scores:
        session.add_score(
            ThreadScore(
                **score_data(
                    dimension_scores=[
                        {"dimension": d, "score": s, "evidence": ["An answer."], "reason": "r"}
                        for d, s in scores.items()
                    ],
                    key_points=[
                        {"key_point_id": "kp1", "status": "unprompted"},
                        {"key_point_id": "kp2", "status": "missing"},
                    ],
                )
            )
        )
    return session


def drill(*tries: int, original: int | None = None, day: int = 0) -> Drill:
    data: dict[str, Any] = {"source": "new"}
    if original is not None:
        data = {
            "source": "interview",
            "session_id": "0123456789ab",
            "original_scores": {"knowledge": original},
        }
    result = Drill(
        topic="Backend developer", level="beginner", question=Question(**question_data()), **data
    )
    for n, score in enumerate(tries):
        at = DAY_0 + timedelta(days=day, hours=n)
        result.add_attempt(
            DrillAttempt(
                id=f"a{n}",
                answer=Answer(text="x y z", metadata=AnswerMetadata(submitted_at=at)),
                score=ThreadScore(
                    **score_data(
                        thread_id=f"a{n}",
                        dimension_scores=[
                            {
                                "dimension": "knowledge",
                                "score": score,
                                "evidence": ["x y z"],
                                "reason": "r",
                            }
                        ],
                        key_points=[
                            {"key_point_id": "kp1", "status": "unprompted"},
                            {"key_point_id": "kp2", "status": "missing"},
                        ],
                    )
                ),
            )
        )
    return result


def test_a_track_shows_scores_oldest_first() -> None:
    sessions = [
        interview(5, knowledge=4, communication=4),
        interview(1, knowledge=2),
        interview(3, knowledge=3, communication=2),
    ]
    [track] = build_progress(sessions, []).tracks
    assert (track.topic, track.level.value) == ("Backend developer", "beginner")
    assert [p.overall_score for p in track.interviews] == [40, 50, 80]
    assert [p.at for p in track.interviews] == sorted(p.at for p in track.interviews)
    knowledge, communication = track.skills
    assert [p.score for p in knowledge.points] == [2, 3, 4]
    assert [p.interview_id for p in communication.points] == [f"{n:012x}" for n in (3, 5)]


def test_only_the_same_topic_and_level_are_compared() -> None:
    tracks = build_progress(
        [
            interview(1, topic="Backend developer", knowledge=2),
            interview(2, topic="senior back-end engineer", knowledge=3),  # the same tuned topic
            interview(3, level="advanced", knowledge=4),
            interview(4, topic="Pastry  chef", knowledge=3),
            interview(5, topic="pastry chef", knowledge=4),
        ],
        [],
    ).tracks
    assert [(t.topic, t.level.value, len(t.interviews)) for t in tracks] == [
        ("pastry chef", "beginner", 2),  # newest interview first
        ("Backend developer", "advanced", 1),
        ("Backend developer", "beginner", 2),
    ]
    assert len({t.key for t in tracks}) == 3


def test_unfinished_and_unscored_interviews_dont_count() -> None:
    sessions = [interview(1, state="question", knowledge=5), interview(2)]
    assert build_progress(sessions, []).tracks == []


def test_practice_counts_from_the_interview_or_the_first_try() -> None:
    practice = build_progress(
        [],
        [
            drill(2, 4, original=1),  # 1 → 4
            drill(3, 5, 2),  # 3 → 5
            drill(2, original=3),  # not better than the interview
            drill(5, day=1),  # strong from the start
            drill(original=1),  # not tried yet
        ],
    ).practice
    assert [(q.start_score, q.best_score, q.tries) for q in practice.questions] == [
        (1, 4, 2),
        (3, 5, 3),
        (5, 5, 1),
        (3, 2, 1),
    ]
    assert (practice.tries, practice.improved, practice.strong) == (7, 2, 3)


def test_progress_api_starts_empty(tmp_path: Path) -> None:
    with api_client(tmp_path / "data", None, key=None) as client:  # works without a model
        body = client.get("/api/progress").json()
    assert body["tracks"] == []
    assert body["practice"] == {"questions": [], "tries": 0, "improved": 0, "strong": 0}
