from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import __version__
from app.core.config import Settings, get_settings
from app.main import create_app

FAKE_KEY = "test-key-123-not-real"


def client_with(settings: Settings) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    with TestClient(app, base_url="http://localhost") as client:
        yield client


@pytest.fixture
def client_without_key(tmp_path: Path) -> Iterator[TestClient]:
    yield from client_with(Settings(_env_file=None, gemini_api_key=None, data_dir=tmp_path))


@pytest.fixture
def client_with_key(tmp_path: Path) -> Iterator[TestClient]:
    yield from client_with(Settings(_env_file=None, gemini_api_key=FAKE_KEY, data_dir=tmp_path))


def test_health_ok(client_without_key: TestClient) -> None:
    response = client_without_key.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["version"] == __version__


def test_health_reports_missing_key(client_without_key: TestClient) -> None:
    assert client_without_key.get("/api/health").json()["llm_configured"] is False


def test_health_reports_key_set(client_with_key: TestClient) -> None:
    assert client_with_key.get("/api/health").json()["llm_configured"] is True


def test_health_never_returns_the_key(client_with_key: TestClient) -> None:
    response = client_with_key.get("/api/health")
    assert FAKE_KEY not in response.text
    assert set(response.json()) == {
        "status",
        "version",
        "llm_configured",
        "llm_provider",
        "llm_model",
    }
