"""The built screens are served at / with strict security headers."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.frontend import NOT_BUILT, mount_frontend
from app.api.security import CONTENT_SECURITY_POLICY
from app.main import create_app


def test_built_screens_are_served(tmp_path: Path) -> None:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>app</title>")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)")
    app = FastAPI()

    @app.get("/api/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    mount_frontend(app, tmp_path)
    client = TestClient(app)
    assert client.get("/").text.startswith("<!doctype html>")
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/ping").json() == {"ok": True}  # the API still wins
    assert client.get("/missing.js").status_code == 404


def test_message_when_the_screens_are_not_built(tmp_path: Path) -> None:
    app = FastAPI()
    mount_frontend(app, tmp_path / "nothing")
    assert TestClient(app).get("/").text == NOT_BUILT


def test_every_response_has_security_headers() -> None:
    client = TestClient(create_app(), base_url="http://localhost")
    for path in ["/", "/api/health", "/api/nope"]:
        response = client.get(path)
        assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'self'" in CONTENT_SECURITY_POLICY
    assert "connect-src 'self'" in CONTENT_SECURITY_POLICY
