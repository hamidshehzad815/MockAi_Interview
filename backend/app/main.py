"""FastAPI application: the JSON API under /api and the built screens at /."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import __version__
from app.api import documents, drills, health, interviews, progress, settings, topics
from app.api.errors import add_error_handlers
from app.api.frontend import mount_frontend
from app.api.security import RequireClientHeader, SecurityHeaders, allowed_hosts
from app.core.config import get_settings


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    services = getattr(app.state, "services", None)
    if services is not None:
        services.close()  # stop background scoring and question writing


def create_app() -> FastAPI:
    # No /docs or /redoc pages: they load scripts from the internet when opened.
    app = FastAPI(
        title="AI Mock Interviewer",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=_lifespan,
    )
    app.add_middleware(RequireClientHeader)
    app.add_middleware(SecurityHeaders)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts(get_settings().host))
    add_error_handlers(app)
    app.include_router(health.router, prefix="/api")
    app.include_router(documents.router, prefix="/api")
    app.include_router(interviews.router, prefix="/api")
    app.include_router(drills.router, prefix="/api")
    app.include_router(progress.router, prefix="/api")
    app.include_router(topics.router, prefix="/api")
    app.include_router(settings.router, prefix="/api")
    mount_frontend(app)
    return app


app = create_app()
