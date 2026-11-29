"""Health check: is the server up, and is an LLM key set?"""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app import __version__
from app.api.services import ServicesDep

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    # Only says whether the LLM is set up; keys are never returned.
    llm_configured: bool
    llm_provider: str
    llm_model: str


@router.get("/health")
def health(services: ServicesDep) -> HealthResponse:
    settings = services.settings
    return HealthResponse(
        status="ok",
        version=__version__,
        llm_configured=settings.llm_configured,
        llm_provider=settings.llm_provider.value,
        llm_model=settings.llm_model,
    )
