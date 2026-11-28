"""Turn our errors into HTTP answers. All their messages are safe to show (no user text)."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.documents import DocumentError, DocumentTooLarge
from app.interview.errors import InvalidMove, PlanningError
from app.llm import LLMError, LLMNotConfigured
from app.scoring import ReviewError
from app.storage import InvalidSessionId, SessionNotFound, SessionUnreadable

logger = logging.getLogger(__name__)

NOT_FOUND = "This interview doesn't exist (it may have been deleted)."

# Most specific first: the first matching class decides the status.
_STATUS: list[tuple[type[Exception], int]] = [
    (SessionNotFound, 404),
    (InvalidSessionId, 404),
    (SessionUnreadable, 500),
    (InvalidMove, 409),
    (DocumentTooLarge, 413),
    (DocumentError, 422),
    (LLMNotConfigured, 503),
    (PlanningError, 503),
    (ReviewError, 503),
    (LLMError, 503),
]


def _message(exc: Exception) -> str:
    if isinstance(exc, SessionNotFound | InvalidSessionId):
        return NOT_FOUND
    return str(exc) or type(exc).__name__


async def _handle(request: Request, exc: Exception) -> JSONResponse:
    status = next(code for cls, code in _STATUS if isinstance(exc, cls))
    logger.info("%s %s -> %d %s", request.method, request.url.path, status, type(exc).__name__)
    return JSONResponse({"detail": _message(exc)}, status_code=status)


def add_error_handlers(app: FastAPI) -> None:
    for cls, _ in _STATUS:
        app.add_exception_handler(cls, _handle)
