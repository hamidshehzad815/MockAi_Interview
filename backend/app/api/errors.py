"""Turn our errors into HTTP answers. All their messages are safe to show (no user text)."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.documents import DocumentError, DocumentTooLarge
from app.drill import AnswerTooShort
from app.interview.errors import InvalidMove, InvalidSkills, PlanningError
from app.llm import LLMError, LLMNotConfigured
from app.scoring import ReviewError, ScoringError
from app.storage import DrillNotFound, InvalidId, NotFound, SessionNotFound, Unreadable

logger = logging.getLogger(__name__)

NOT_FOUND = "This interview doesn't exist (it may have been deleted)."
DRILL_NOT_FOUND = "This drill doesn't exist (it may have been deleted)."

# Most specific first: the first matching class decides the status.
_STATUS: list[tuple[type[Exception], int]] = [
    (NotFound, 404),
    (InvalidId, 404),
    (Unreadable, 500),
    (InvalidMove, 409),
    (DocumentTooLarge, 413),
    (DocumentError, 422),
    (AnswerTooShort, 422),
    (InvalidSkills, 422),
    (LLMNotConfigured, 503),
    (PlanningError, 503),
    (ReviewError, 503),
    (ScoringError, 503),
    (LLMError, 503),
]


def _message(exc: Exception) -> str:
    if isinstance(exc, DrillNotFound):
        return DRILL_NOT_FOUND
    if isinstance(exc, SessionNotFound | InvalidId):
        return NOT_FOUND
    return str(exc) or type(exc).__name__


async def _handle(request: Request, exc: Exception) -> JSONResponse:
    status = next(code for cls, code in _STATUS if isinstance(exc, cls))
    logger.info("%s %s -> %d %s", request.method, request.url.path, status, type(exc).__name__)
    return JSONResponse({"detail": _message(exc)}, status_code=status)


def add_error_handlers(app: FastAPI) -> None:
    for cls, _ in _STATUS:
        app.add_exception_handler(cls, _handle)
