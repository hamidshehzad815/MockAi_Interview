"""Real extraction with Gemini on the made-up resume. Skipped by default (`pytest -m live`)."""

import pytest
from documents_factory import FAKE_EMAIL, JOB_TEXT, RESUME_TEXT

from app.core.config import Settings
from app.documents import DocumentType, prepare_document
from app.llm import get_provider

pytestmark = [pytest.mark.live, pytest.mark.anyio]


@pytest.fixture
def settings() -> Settings:
    settings = Settings()
    if not settings.llm_configured:
        pytest.skip("GEMINI_API_KEY is not set in .env")
    return settings


async def test_live_resume_extraction(settings: Settings) -> None:
    doc = await prepare_document(
        RESUME_TEXT.encode(), "resume.txt", DocumentType.RESUME, get_provider(settings)
    )
    assert doc.extraction_error is None
    assert doc.profile is not None
    assert "python" in {s.casefold() for s in doc.profile.skills}
    assert doc.profile.experience and doc.profile.experience[0].company == "Acme Corp"
    assert FAKE_EMAIL not in doc.markdown


async def test_live_job_extraction(settings: Settings) -> None:
    doc = await prepare_document(
        JOB_TEXT.encode(), "job.md", DocumentType.JOB_POSTING, get_provider(settings)
    )
    assert doc.extraction_error is None
    assert doc.job is not None
    assert "python" in {s.casefold() for s in doc.job.must_have}
