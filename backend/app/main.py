"""FastAPI application."""

from fastapi import FastAPI

from app import __version__
from app.api import health


def create_app() -> FastAPI:
    app = FastAPI(title="AI Mock Interviewer", version=__version__)
    app.include_router(health.router, prefix="/api")
    return app


app = create_app()
