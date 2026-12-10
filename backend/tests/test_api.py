"""The HTTP API (scripted LLM, temporary data folder, no network)."""

from pathlib import Path
from typing import Any

import pytest
from api_client import HEADERS, api_client
from documents_factory import FAKE_EMAIL, RESUME_TEXT
from fastapi.testclient import TestClient
from interview_factory import questions_for_any_section, score_for_any_thread
from llm_script import ScriptedLLM

from app.api.documents import NO_LLM
from app.api.services import Services
from app.documents.convert import MAX_BYTES
from app.documents.extract import ProfileDraft
from app.interview.flow import CLOSING, FollowUpDraft
from app.llm import LLMUnavailable
from app.scoring.review import ReviewDraft
from app.storage import SessionStore

SETUP = {"level": "intermediate", "topic": "backend developer"}
REVIEW = ReviewDraft(summary="A solid interview.", top_three=["Give examples."])


def scripted(**overrides: Any) -> ScriptedLLM:
    handlers: dict[str, Any] = {
        "QuestionsDraft": questions_for_any_section,
        "FollowUpDraft": FollowUpDraft(action="move_on"),
        "ScoreDraft": score_for_any_thread(),
        "ReviewDraft": REVIEW,
        "ProfileDraft": ProfileDraft(skills=["Python", "FastAPI"]),
        "text": "The team builds payment APIs.",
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


def start(client: TestClient, **setup: Any) -> dict[str, Any]:
    response = client.post("/api/interviews", json={**SETUP, **setup})
    assert response.status_code == 201, response.text
    return response.json()


def run_to_the_end(client: TestClient, interview_id: str) -> dict[str, Any]:
    url = f"/api/interviews/{interview_id}"
    body = client.get(url).json()
    n = 0
    while body["state"] in {"warm_up", "question", "follow_up"}:
        n += 1
        body = client.post(f"{url}/answer", json={"text": f"Answer {n} about hashing."}).json()
    body = client.post(f"{url}/answer", json={"text": "No, thank you."}).json()
    assert body["state"] == "closing"
    return client.post(f"{url}/finish").json()


# --- safety ------------------------------------------------------------------------------


def test_docs_pages_are_off(client: TestClient) -> None:
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404


def test_only_local_host_names_are_accepted(client: TestClient) -> None:
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/health", headers={"host": "127.0.0.1:8000"}).status_code == 200


def test_changes_need_the_app_header(client: TestClient) -> None:
    response = client.post("/api/interviews", json=SETUP, headers={"x-mock-interviewer": ""})
    assert response.status_code == 403
    assert client.get("/api/interviews", headers={"x-mock-interviewer": ""}).status_code == 200


# --- a whole interview ----------------------------------------------------------------------


def test_whole_interview_through_the_api(client: TestClient, llm: ScriptedLLM) -> None:
    body = start(client, options={"soft_timer": True})
    assert body["state"] == "warm_up" and body["waiting_for_answer"]
    assert body["planned"] == 7 and body["answered"] == 0
    assert body["options"] == {"soft_timer": True, "disable_paste": False}
    assert body["topic_tuned"]
    assert [(x["name"], x["planned"], x["answered"]) for x in body["sections"]] == [
        ("warm-up", 1, 0),
        ("core skills", 4, 0),
        ("behavioral", 2, 0),
    ]
    assert body["current_section"] == "warm-up"
    [greeting] = body["messages"]
    assert greeting["speaker"] == "interviewer" and greeting["text"].startswith("Hello")

    interview_id = body["id"]
    report_url = f"/api/interviews/{interview_id}/report"
    assert client.get(report_url).status_code == 409  # not finished yet

    body = run_to_the_end(client, interview_id)
    assert all(x["answered"] == x["planned"] for x in body["sections"])
    assert body["current_section"] is None
    assert body["state"] == "report" and body["report_ready"] and body["review_available"]
    assert body["answered"] == 7
    assert body["messages"][-1]["text"].endswith(CLOSING)
    assert client.post(f"/api/interviews/{interview_id}/finish").json()["state"] == "report"

    report = client.get(report_url).json()
    assert report["summary"] == "A solid interview."
    assert len(report["questions"]) == 7 and report["dimensions"]

    markdown = client.get(f"{report_url}.md")
    assert markdown.headers["content-type"].startswith("text/markdown")
    assert (
        'filename="interview-report-backend-developer-' in markdown.headers["content-disposition"]
    )
    assert markdown.text.startswith("# Interview report: backend developer (intermediate)")

    assert report["overall_score"] == 60  # every answer got 3 / 5
    assert report["overall_answers"] == 6

    [summary] = client.get("/api/interviews").json()
    assert summary["overall_score"] == 60
    assert summary["id"] == interview_id and summary["state"] == "report"

    late = client.post(f"/api/interviews/{interview_id}/answer", json={"text": "too late"})
    assert late.status_code == 409


def test_history_hides_scores_until_the_report_is_ready(client: TestClient) -> None:
    url = f"/api/interviews/{start(client)['id']}"
    for text in ("I build APIs.", "A hash map uses buckets."):
        client.post(f"{url}/answer", json={"text": text})
    [item] = client.get("/api/interviews").json()  # already scored quietly
    assert item["overall_score"] is None


def test_ending_early(client: TestClient) -> None:
    interview_id = start(client)["id"]
    url = f"/api/interviews/{interview_id}"
    client.post(f"{url}/answer", json={"text": "I build APIs."})
    body = client.post(f"{url}/end").json()
    assert body["state"] == "closing" and not body["waiting_for_answer"]
    assert client.post(f"{url}/end").status_code == 409
    body = client.post(f"{url}/finish").json()
    assert body["report_ready"] and body["answered"] == 1


def test_interview_continues_after_a_server_restart(tmp_path: Path) -> None:
    data = tmp_path / "data"
    with api_client(data, scripted()) as first:
        interview_id = start(first)["id"]
    with api_client(data, scripted()) as second:  # nothing in memory now
        body = second.post(
            f"/api/interviews/{interview_id}/answer", json={"text": "I build APIs."}
        ).json()
        assert body["state"] == "question" and body["answered"] == 1


def test_delete_an_interview(client: TestClient) -> None:
    interview_id = start(client)["id"]
    assert client.delete(f"/api/interviews/{interview_id}").status_code == 204
    response = client.get(f"/api/interviews/{interview_id}")
    assert response.status_code == 404
    assert "doesn't exist" in response.json()["detail"]
    assert client.get("/api/interviews").json() == []


def test_failed_review_can_be_retried(tmp_path: Path) -> None:
    llm = scripted(ReviewDraft=LLMUnavailable("busy"))
    with api_client(tmp_path / "data", llm) as client:
        interview_id = start(client)["id"]
        url = f"/api/interviews/{interview_id}"
        client.post(f"{url}/answer", json={"text": "I build APIs."})
        client.post(f"{url}/end")
        body = client.post(f"{url}/finish").json()
        assert body["report_ready"] and not body["review_available"]
        assert client.get(f"{url}/report").json()["summary"] is None

        llm.on("ReviewDraft", REVIEW)
        result = client.post(f"{url}/review").json()
        assert result["review_available"] and result["report"]["summary"] == "A solid interview."


# --- bad requests ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "setup",
    [
        {"level": "expert", "topic": "x"},
        {"level": "beginner", "topic": ""},
        {"level": "beginner", "topic": "x" * 201},
        {"level": "beginner", "topic": "x", "surprise": 1},
        {"level": "beginner", "topic": "x", "resume_markdown": "x" * 60_001},
    ],
)
def test_bad_setup_is_refused(client: TestClient, setup: dict[str, Any]) -> None:
    assert client.post("/api/interviews", json=setup).status_code == 422


def test_bad_answers_and_ids(client: TestClient) -> None:
    interview_id = start(client)["id"]
    url = f"/api/interviews/{interview_id}/answer"
    assert client.post(url, json={"text": "   "}).status_code == 422
    assert client.post(url, json={"text": "x" * 8_001}).status_code == 422
    assert client.get("/api/interviews/0123456789ab").status_code == 404
    assert client.get("/api/interviews/../../etc").status_code == 404
    assert client.get("/api/interviews/NOT-AN-ID").status_code == 422


def test_no_llm_key_gives_a_clear_message(tmp_path: Path) -> None:
    with api_client(tmp_path / "data", None, key=None) as client:
        response = client.post("/api/interviews", json=SETUP)
        assert response.status_code == 503
        assert "GEMINI_API_KEY" in response.json()["detail"]


def test_first_question_failure_is_a_503(tmp_path: Path) -> None:
    with api_client(tmp_path / "data", scripted(QuestionsDraft=LLMUnavailable("busy"))) as client:
        response = client.post("/api/interviews", json=SETUP)
        assert response.status_code == 503
        assert "first question" in response.json()["detail"]


# --- documents ---------------------------------------------------------------------------------


def upload(client: TestClient, data: bytes, name: str = "resume.txt", **form: str) -> Any:
    return client.post(
        "/api/documents",
        files={"file": (name, data, "text/plain")},
        data={"doc_type": "resume", **form},
    )


def test_resume_is_redacted_and_extracted(client: TestClient, llm: ScriptedLLM) -> None:
    response = upload(client, RESUME_TEXT.encode(), known_names="Someone Else")
    assert response.status_code == 200, response.text
    body = response.json()
    assert FAKE_EMAIL not in body["markdown"] and "[EMAIL]" in body["markdown"]
    assert body["redactions"]["email"] == 1
    assert body["profile"]["skills"] == ["Python", "FastAPI"]
    assert body["extraction_error"] is None
    assert FAKE_EMAIL not in llm.calls_for("ProfileDraft")[0].prompt  # only redacted text


def test_documents_without_an_llm_are_still_redacted(tmp_path: Path) -> None:
    with api_client(tmp_path / "data", None, key=None) as client:
        body = upload(client, RESUME_TEXT.encode()).json()
        assert "[EMAIL]" in body["markdown"] and body["profile"] is None
        assert body["extraction_error"] == NO_LLM


def test_bad_documents_are_refused(client: TestClient) -> None:
    assert upload(client, b"x" * (MAX_BYTES + 1)).status_code == 413
    assert upload(client, b"\x89PNG\r\n\x1a\n" + b"\0" * 50, name="photo.png").status_code == 422
    assert upload(client, b"   ").status_code == 422
    response = client.post(
        "/api/documents", files={"file": ("r.txt", b"text")}, data={"doc_type": "letter"}
    )
    assert response.status_code == 422


def test_services_build_the_llm_from_settings(tmp_path: Path) -> None:
    from app.core.config import Settings

    services = Services(Settings(_env_file=None, gemini_api_key="k", data_dir=tmp_path))
    assert services.llm().name == "gemini"
    assert isinstance(services.store, SessionStore)
    assert HEADERS  # used by the client
