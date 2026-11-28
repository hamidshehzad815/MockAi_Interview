"""Health check: is the server up, and is an LLM key set?"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app import __version__
from app.core.config import Settings, get_settings

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    # Only says whether the LLM is set up; keys are never returned.
    llm_configured: bool
    llm_provider: str
    llm_model: str


@router.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=__version__,
        llm_configured=settings.llm_configured,
        llm_provider=settings.llm_provider.value,
        llm_model=settings.llm_model,
    )
