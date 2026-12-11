"""Drill mode: the model, the store, the logic and the API (scripted LLM, no network)."""

import logging
import stat
import sys
from pathlib import Path
from typing import Any

import pytest
from api_client import api_client
from factories import question_data, score_data
from fastapi.testclient import TestClient
from interview_factory import questions_draft, questions_for_any_section, score_for_any_thread
from llm_script import ScriptedLLM
from pydantic import ValidationError

from app.interview.flow import FollowUpDraft
from app.llm import LLMUnavailable
from app.models import Answer, Drill, DrillAttempt, Question, ThreadScore
from app.scoring.review import ReviewDraft
from app.storage import DrillNotFound, DrillStore, Unreadable

ANSWER = "A hash map uses a hash function to pick a bucket."
SECRET = "My manager Bob at Initech was always shouting"


def scripted(**overrides: Any) -> ScriptedLLM:
    handlers: dict[str, Any] = {
        "QuestionsDraft": questions_for_any_section,
        "FollowUpDraft": FollowUpDraft(action="move_on"),
        "ScoreDraft": score_for_any_thread(2),
        "ReviewDraft": ReviewDraft(summary="Keep going.", top_three=["Give examples."]),
        "text": "Sure.",
    }
    handlers.update(overrides)
    return ScriptedLLM(**handlers)


@pytest.fixture
def llm() -> ScriptedLLM:
    return scripted()


@pytest.fixture
def client(tmp_path: Path, llm: ScriptedLLM) -> Any:
    with api_client(tmp_path / "data", llm) as c:
        yield c


def finished_interview(client: TestClient, answers: int = 3) -> dict[str, Any]:
    """Warm-up + `answers - 1` core questions answered, then ended. Returns the report."""
    body = client.post(
        "/api/interviews", json={"level": "intermediate", "topic": "Backend developer"}
    ).json()
    url = f"/api/interviews/{body['id']}"
    for n in range(answers):
        client.post(f"{url}/answer", json={"text": f"Interview answer {n} about hashing."})
    client.post(f"{url}/end")
    client.post(f"{url}/finish")
    return client.get(f"{url}/report").json()


def practise(client: TestClient, report: dict[str, Any], index: int = 1) -> dict[str, Any]:
    response = client.post(
        "/api/drills/from-interview",
        json={
            "session_id": report["session_id"],
            "thread_id": report["questions"][index]["thread_id"],
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def attempt(client: TestClient, drill_id: str, text: str = ANSWER, **extra: Any) -> Any:
    return client.post(f"/api/drills/{drill_id}/attempts", json={"text": text, **extra})


# --- model and store -------------------------------------------------------------------------


def make_drill(**overrides: Any) -> Drill:
    data: dict[str, Any] = {
        "topic": "python developer",
        "level": "beginner",
        "source": "new",
        "question": Question(**question_data()),
    }
    data.update(overrides)
    return Drill(**data)


def test_a_drill_is_saved_privately_and_read_back(tmp_path: Path) -> None:
    store = DrillStore(tmp_path / "data")
    drill = make_drill(
        source="interview", session_id="0123456789ab", original_scores={"knowledge": 2}
    )
    score = score_data(
        thread_id="a1",
        key_points=[
            {"key_point_id": "kp1", "status": "unprompted"},
            {"key_point_id": "kp2", "status": "missing"},
        ],
    )
    drill.add_attempt(DrillAttempt(id="a1", answer=Answer(text=SECRET), score=ThreadScore(**score)))
    store.save(drill)
    assert store.load(drill.id) == drill
    assert store.for_question("q1") == drill and store.for_question("other") is None
    path = tmp_path / "data" / "drills" / f"{drill.id}.json"
    if sys.platform != "win32":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert SECRET not in repr(drill)

    path.write_text("{broken")
    with pytest.raises(Unreadable, match=r"Drill .*\(broken JSON\)"):
        store.load(drill.id)
    store.delete(drill.id)
    with pytest.raises(DrillNotFound):
        store.load(drill.id)


def test_a_drill_checks_its_contents() -> None:
    prompted = DrillAttempt(
        id="a1", answer=Answer(text="x"), score=ThreadScore(**score_data(thread_id="a1"))
    )
    for bad in (
        {"source": "interview"},  # without saying which one
        {"session_id": "0123456789ab"},  # a new question has no interview
        {"schema_version": 99},
        {"original_scores": {"integrity": 3}},
        {"attempts": [prompted]},  # nothing can be prompted without follow-ups
    ):
        with pytest.raises(ValidationError):
            make_drill(**bad)


# --- from an interview to a better score --------------------------------------------------------


def test_practising_a_weak_question_until_it_is_mastered(
    client: TestClient, llm: ScriptedLLM
) -> None:
    report = finished_interview(client)
    weak = client.get("/api/drills/weak-questions").json()
    # the warm-up is left out, the two core questions (2 / 5 each) are in
    assert {w["thread_id"] for w in weak} == {q["thread_id"] for q in report["questions"][1:]}
    assert all(w["score"] == 2 and w["drill_id"] is None for w in weak)

    drill = practise(client, report)
    assert drill["question"] == report["questions"][1]["question"]
    assert drill["source"] == "interview" and drill["session_id"] == report["session_id"]
    assert drill["original_score"] == 2 and drill["best_score"] is None
    assert drill["attempts"] == []

    body = attempt(client, drill["id"], seconds=42.5).json()
    assert [body[k] for k in ("first_score", "latest_score", "best_score")] == [2, 2, 2]
    [first] = body["attempts"]
    assert first["answer"] == ANSWER and first["seconds"] == 42.5 and first["score"] == 2
    assert first["better_answer"] == "A better answer."
    assert first["skills"][0]["quotes"] == [ANSWER]
    assert first["skills"][0]["band"] == "needs_work" and first["skills"][0]["reason"]
    [w] = [w for w in client.get("/api/drills/weak-questions").json() if w["drill_id"]]
    assert w["drill_id"] == drill["id"] and w["best_score"] == 2  # still weak

    llm.on("ScoreDraft", score_for_any_thread(4))
    body = attempt(client, drill["id"]).json()
    assert [body[k] for k in ("original_score", "first_score", "best_score")] == [2, 2, 4]
    weak = client.get("/api/drills/weak-questions").json()
    assert drill["question"] not in [w["question"] for w in weak] and len(weak) == 1

    llm.on("ScoreDraft", score_for_any_thread(1))
    body = attempt(client, drill["id"]).json()
    assert body["latest_score"] == 1 and body["best_score"] == 4 and body["attempt_count"] == 3
    [summary] = client.get("/api/drills").json()
    assert summary["attempt_count"] == 3 and "attempts" not in summary


def test_starting_the_same_question_again_continues_its_drill(client: TestClient) -> None:
    report = finished_interview(client)
    drill = practise(client, report)
    attempt(client, drill["id"])
    again = practise(client, report)
    assert again["id"] == drill["id"] and again["attempt_count"] == 1
    assert len(client.get("/api/drills").json()) == 1


def test_strong_answers_are_not_weak_but_can_be_practised(tmp_path: Path) -> None:
    with api_client(tmp_path / "data", scripted(ScoreDraft=score_for_any_thread(4))) as client:
        report = finished_interview(client)
        assert client.get("/api/drills/weak-questions").json() == []
        assert practise(client, report)["original_score"] == 4
        assert practise(client, report, index=0)["section"] == "warm-up"


def test_unfinished_interviews_give_nothing_away(client: TestClient) -> None:
    body = client.post(
        "/api/interviews", json={"level": "beginner", "topic": "Backend developer"}
    ).json()
    url = f"/api/interviews/{body['id']}"
    for _ in range(2):
        client.post(f"{url}/answer", json={"text": "I build APIs every day."})
    assert client.get("/api/drills/weak-questions").json() == []  # already scored quietly
    response = client.post(
        "/api/drills/from-interview",
        json={"session_id": body["id"], "thread_id": "0123456789ab"},
    )
    assert response.status_code == 409


def test_a_drill_outlives_its_interview(client: TestClient) -> None:
    report = finished_interview(client)
    drill = practise(client, report)
    client.delete(f"/api/interviews/{report['session_id']}")
    assert client.get("/api/drills/weak-questions").json() == []
    body = attempt(client, drill["id"]).json()
    assert body["session_id"] is None and body["original_score"] == 2
    assert body["attempt_count"] == 1


# --- scoring rules ------------------------------------------------------------------------------


def test_the_rubric_stays_hidden_until_an_attempt(client: TestClient) -> None:
    response = client.post(
        "/api/drills/new", json={"topic": "Backend developer", "level": "beginner"}
    )
    for hidden in ("Collisions are handled", "Adds collisions and resizing", "rubric", "key_point"):
        assert hidden not in response.text


def test_missing_core_point_caps_the_score_at_4(client: TestClient, llm: ScriptedLLM) -> None:
    drill = client.post(
        "/api/drills/new", json={"topic": "Backend developer", "level": "beginner"}
    ).json()
    llm.on("ScoreDraft", score_for_any_thread(5, kp_status="missing"))
    body = attempt(client, drill["id"]).json()
    assert body["latest_score"] == 4
    assert "Collisions are handled" in body["attempts"][0]["missing"]
    # "prompted" can't happen without follow-ups: it counts as given
    llm.on("ScoreDraft", score_for_any_thread(5, kp_status="prompted"))
    assert attempt(client, drill["id"]).json()["latest_score"] == 5


def test_a_failed_score_saves_nothing_and_can_be_sent_again(
    client: TestClient, llm: ScriptedLLM
) -> None:
    drill = practise(client, finished_interview(client))
    llm.on("ScoreDraft", LLMUnavailable("The model is busy."))
    response = attempt(client, drill["id"])
    assert response.status_code == 503 and "busy" in response.json()["detail"]
    assert client.get(f"/api/drills/{drill['id']}").json()["attempts"] == []
    llm.on("ScoreDraft", score_for_any_thread(3))
    assert attempt(client, drill["id"]).json()["latest_score"] == 3


@pytest.mark.parametrize("text", ["no", "hash map", " ", "x" * 8_001])
def test_answers_that_cant_be_scored_are_refused(
    client: TestClient, llm: ScriptedLLM, text: str
) -> None:
    drill = practise(client, finished_interview(client, answers=2))
    calls = len(llm.calls)
    assert attempt(client, drill["id"], text).status_code == 422
    assert len(llm.calls) == calls  # no quota used


# --- new questions ------------------------------------------------------------------------------


def test_new_question_avoids_what_was_asked_before(client: TestClient, llm: ScriptedLLM) -> None:
    report = finished_interview(client)
    setup = {"topic": "backend developer", "level": "intermediate"}
    response = client.post("/api/drills/new", json=setup)
    assert response.status_code == 201
    first = response.json()
    assert first["source"] == "new" and first["original_score"] is None
    assert first["section"] == "core skills" and first["session_id"] is None
    second = client.post("/api/drills/new", json={**setup, "behavioral": True}).json()
    assert second["section"] == "behavioral" and second["id"] != first["id"]
    prompt = llm.calls_for("QuestionsDraft")[-1].prompt
    assert "- Write 1 question" in prompt
    avoid = prompt.split("Questions to avoid")[1]
    assert first["question"] in avoid and report["questions"][1]["question"] in avoid


def test_behavioral_topics_get_behavioral_questions(client: TestClient) -> None:
    body = {"topic": "General behavioral", "level": "beginner"}
    assert client.post("/api/drills/new", json=body).json()["section"] == "behavioral"


def test_new_question_is_retried_only_when_it_was_unusable(tmp_path: Path) -> None:
    body = {"topic": "Backend developer", "level": "beginner"}
    flaky = scripted(QuestionsDraft=[questions_draft(0), questions_draft(1)])
    with api_client(tmp_path / "a", flaky) as client:
        assert client.post("/api/drills/new", json=body).status_code == 201
    down = scripted(QuestionsDraft=LLMUnavailable("The model is busy."))
    with api_client(tmp_path / "b", down) as client:
        assert client.post("/api/drills/new", json=body).status_code == 503
        assert len(down.calls) == 1  # the provider already retried
        assert client.get("/api/drills").json() == []


# --- the rest ------------------------------------------------------------------------------------


def test_delete_and_unknown_drills(client: TestClient) -> None:
    report = finished_interview(client)
    drill = practise(client, report)
    assert client.delete(f"/api/drills/{drill['id']}").status_code == 204
    response = client.get(f"/api/drills/{drill['id']}")
    assert response.status_code == 404 and "drill doesn't exist" in response.json()["detail"]
    assert client.get("/api/drills/NOT-AN-ID").status_code == 422
    unknown = {"session_id": report["session_id"], "thread_id": "0123456789ab"}
    response = client.post("/api/drills/from-interview", json=unknown)
    assert response.status_code == 404 and "question isn't in" in response.json()["detail"]


def test_changes_need_the_app_header(client: TestClient) -> None:
    body = {"topic": "x", "level": "beginner"}
    response = client.post("/api/drills/new", json=body, headers={"x-mock-interviewer": ""})
    assert response.status_code == 403


def test_logs_never_contain_drill_answers(
    client: TestClient, llm: ScriptedLLM, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    drill = practise(client, finished_interview(client))
    attempt(client, drill["id"], SECRET)
    llm.on("ScoreDraft", LLMUnavailable("busy"))
    attempt(client, drill["id"], SECRET)
    assert "drill=" in caplog.text and SECRET not in caplog.text
