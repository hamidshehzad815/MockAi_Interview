"""A test client for the API with a scripted LLM and a temporary data folder."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.security import CLIENT_HEADER
from app.api.services import Services
from app.core.config import Settings, get_settings
from app.main import create_app
from app.storage import SessionStore

HEADERS = {CLIENT_HEADER: "1"}


@contextmanager
def api_client(
    data_dir: Path, llm: object | None, *, key: str | None = "test-key-not-real"
) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, gemini_api_key=key, data_dir=data_dir)
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    app.state.services = Services(
        settings,
        llm=llm,
        store=SessionStore(data_dir),
        background=False,  # type: ignore[arg-type]
    )
    with TestClient(app, base_url="http://localhost", headers=HEADERS) as client:
        yield client
