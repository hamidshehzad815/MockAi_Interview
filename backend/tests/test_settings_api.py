"""The Settings screen's API (in-memory keychain, temporary folder, no network)."""

from pathlib import Path
from typing import Any

import httpx2
import pytest
from api_client import api_client
from conftest import MemoryKeyring
from fastapi.testclient import TestClient

from app.api import settings as settings_api
from app.core.user_settings import KEYRING_SERVICE
from app.llm import LLMRateLimited
from app.llm.fake import FakeProvider

KEY = "AIzaTestKeyNotReal9f2x"
FORM = {
    "llm_provider": "gemini",
    "gemini_model": "gemini-3.5-flash-lite",
    "openai_base_url": "http://localhost:11434/v1",
    "openai_model": "",
}


@pytest.fixture
def client(tmp_path: Path) -> Any:
    with api_client(tmp_path / "data", None, key=None) as c:
        yield c


def test_nothing_set_up_yet(client: TestClient) -> None:
    body = client.get("/api/settings").json()
    assert body["llm_provider"] == "gemini" and not body["configured"]
    assert body["gemini_key"] == {"set": False, "hint": None, "source": None}
    assert body["keychain"] is True
    assert body["data_dir"].endswith("data")
    assert client.get("/api/health").json()["llm_configured"] is False


def test_saving_a_key_sets_up_the_app_right_away(
    client: TestClient, memory_keychain: MemoryKeyring
) -> None:
    body = client.put("/api/settings", json={**FORM, "gemini_api_key": KEY}).json()
    assert body["configured"] and body["gemini_model"] == "gemini-3.5-flash-lite"
    assert body["gemini_key"] == {"set": True, "hint": "…9f2x", "source": "app"}
    assert memory_keychain.items[(KEYRING_SERVICE, "gemini_api_key")] == KEY

    health = client.get("/api/health").json()
    assert health["llm_configured"] and health["llm_model"] == "gemini-3.5-flash-lite"

    # the key is never sent back in full
    for response in (client.get("/api/settings"), client.get("/api/health")):
        assert KEY not in response.text

    # saving again without a key keeps it; "" removes it
    assert client.put("/api/settings", json=FORM).json()["gemini_key"]["set"]
    body = client.put("/api/settings", json={**FORM, "gemini_api_key": ""}).json()
    assert not body["gemini_key"]["set"] and not body["configured"]


def test_switching_to_ollama(client: TestClient) -> None:
    form = {**FORM, "llm_provider": "openai_compatible", "openai_model": "qwen3:8b"}
    body = client.put("/api/settings", json=form).json()
    assert body["configured"] and body["openai_key"]["set"] is False  # Ollama needs no key
    assert client.get("/api/health").json()["llm_model"] == "qwen3:8b"


def test_key_from_env_shows_its_source(tmp_path: Path) -> None:
    with api_client(tmp_path / "data", None, key="env-key-1234567890") as client:
        assert client.get("/api/settings").json()["gemini_key"]["source"] == "env"


@pytest.mark.parametrize(
    "bad",
    [
        {"gemini_model": ""},
        {"openai_base_url": "ftp://x"},
        {"openai_base_url": "not a url"},
        {"gemini_api_key": "has a space"},
        {"llm_provider": "openai"},
    ],
)
def test_bad_settings_are_refused(client: TestClient, bad: dict[str, str]) -> None:
    assert client.put("/api/settings", json={**FORM, **bad}).status_code == 422


def test_changing_settings_needs_the_app_header(client: TestClient) -> None:
    response = client.put("/api/settings", json=FORM, headers={"x-mock-interviewer": ""})
    assert response.status_code == 403


def test_connection_test_uses_the_unsaved_values(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[Any] = []

    def fake_get_provider(settings: Any, **options: Any) -> FakeProvider:
        seen.append((settings, options))
        return FakeProvider('{"ok": true}', LLMRateLimited("Quota reached."))

    monkeypatch.setattr(settings_api, "get_provider", fake_get_provider)
    body = client.post("/api/settings/test", json={**FORM, "gemini_api_key": KEY}).json()
    assert body["ok"] and body["message"].startswith("Fake OK")
    settings, options = seen[0]
    assert settings.gemini_api_key.get_secret_value() == KEY
    assert options == {"timeout_s": 20.0, "transient_retries": 0}
    assert not client.get("/api/settings").json()["gemini_key"]["set"]  # nothing saved

    monkeypatch.setattr(
        settings_api, "get_provider", lambda s, **o: FakeProvider(LLMRateLimited("Quota reached."))
    )
    body = client.post("/api/settings/test", json=FORM).json()
    assert body == {"ok": False, "message": "Quota reached."}


def test_connection_test_without_a_key(client: TestClient) -> None:
    body = client.post("/api/settings/test", json=FORM).json()
    assert not body["ok"] and "GEMINI_API_KEY" in body["message"]


def mock_server(handler: Any) -> Any:
    return lambda: httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


def test_listing_the_models_of_a_local_server(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    requests: list[httpx2.Request] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        return httpx2.Response(200, json={"data": [{"id": "qwen3:8b"}, {"id": "llama3.2"}]})

    monkeypatch.setattr(settings_api, "http_client", mock_server(handler))
    body = client.post(
        "/api/settings/models", json={"base_url": "http://localhost:11434/v1/"}
    ).json()
    assert body == {"models": ["llama3.2", "qwen3:8b"]}
    assert str(requests[0].url) == "http://localhost:11434/v1/models"
    assert "authorization" not in requests[0].headers


def test_listing_models_when_the_server_is_down(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused")

    monkeypatch.setattr(settings_api, "http_client", mock_server(down))
    response = client.post("/api/settings/models", json={"base_url": "http://localhost:11434/v1"})
    assert response.status_code == 503
    assert "Is the server" in response.json()["detail"]
