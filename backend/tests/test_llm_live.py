"""Real Gemini calls. Skipped by default; run with `uv run pytest -m live`.

Uses your key from `.env` and a little free-tier quota.
"""

import pytest
from pydantic import BaseModel

from app.core.config import Settings
from app.llm import get_provider
from app.llm.check import run_check

pytestmark = [pytest.mark.live, pytest.mark.anyio]


class Question(BaseModel):
    text: str
    difficulty: int


@pytest.fixture
def settings() -> Settings:
    settings = Settings()
    if not settings.llm_configured:
        pytest.skip("GEMINI_API_KEY is not set in .env")
    return settings


async def test_live_check_passes(settings: Settings) -> None:
    message = await run_check(get_provider(settings))
    assert "OK" in message


async def test_live_json_matches_schema(settings: Settings) -> None:
    q = await get_provider(settings).generate_json(
        system="You write short interview questions.",
        prompt="One beginner question about Python lists. Difficulty is 1 to 5.",
        schema=Question,
    )
    assert q.text.strip()
    assert 1 <= q.difficulty <= 5
