"""Serve the built screens (frontend/dist) at /, next to the API."""

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.core.config import REPO_ROOT

FRONTEND_DIST = REPO_ROOT / "frontend" / "dist"

NOT_BUILT = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>AI Mock Interviewer</title></head><body style="font-family:system-ui;margin:3rem">
<h1>The screens aren't built yet</h1>
<p>In the <code>frontend</code> folder, run <code>npm install</code> and then
<code>npm run build</code>, and reload this page. The API is already running at
<code>/api</code>.</p></body></html>"""


def frontend_dir() -> Path:
    """The built screens: inside a packaged app the launcher says where they are."""
    override = os.environ.get("MOCK_INTERVIEWER_FRONTEND")
    return Path(override) if override else FRONTEND_DIST


def mount_frontend(app: FastAPI, dist: Path | None = None) -> None:
    """Call last, after the API routes, so /api always wins."""
    dist = dist or frontend_dir()
    if (dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=dist, html=True), name="frontend")
        return

    @app.get("/", include_in_schema=False)
    def not_built() -> HTMLResponse:
        return HTMLResponse(NOT_BUILT)
