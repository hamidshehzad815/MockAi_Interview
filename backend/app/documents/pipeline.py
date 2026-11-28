"""Resume or job posting → Markdown → redacted → extracted.

Converting and redacting happen on this computer. Only the redacted text is sent to the
LLM, and the original file is never written to disk.
"""

import asyncio
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from app.documents.convert import DocumentKind, to_markdown
from app.documents.extract import extract_job, extract_profile
from app.documents.redact import RedactionKind, redact
from app.llm import LLMError, LLMProvider
from app.models import CandidateProfile, JobRequirements

logger = logging.getLogger(__name__)


class DocumentType(StrEnum):
    RESUME = "resume"
    JOB_POSTING = "job_posting"


@dataclass(frozen=True)
class PreparedDocument:
    doc_type: DocumentType
    markdown: str = field(repr=False)  # redacted: this is what gets saved and shown
    kind: DocumentKind
    pages: int | None
    ocr_pages: int
    redactions: dict[RedactionKind, int]
    profile: CandidateProfile | None = field(default=None, repr=False)  # resumes
    job: JobRequirements | None = field(default=None, repr=False)  # job postings
    # Safe to show; set when extraction failed (the redacted Markdown is still usable).
    extraction_error: str | None = None


async def prepare_document(
    data: bytes,
    filename: str,
    doc_type: DocumentType,
    llm: LLMProvider | None,
    *,
    known_names: Iterable[str] = (),
) -> PreparedDocument:
    """Convert and redact locally, then extract with `llm` (skipped if `llm` is None).

    Raises `DocumentError` if the file can't be used. LLM problems don't raise: the
    redacted Markdown is kept and `extraction_error` says what went wrong.
    """
    converted = await asyncio.to_thread(to_markdown, data, filename)  # OCR can take seconds
    redacted = redact(
        converted.markdown,
        known_names=known_names,
        detect_name=doc_type is DocumentType.RESUME,
    )

    profile = job = None
    error: str | None = None
    if llm is not None:
        try:
            if doc_type is DocumentType.RESUME:
                profile = await extract_profile(llm, redacted.markdown)
            else:
                job = await extract_job(llm, redacted.markdown)
        except LLMError as exc:  # messages are safe to show (no document text)
            error = str(exc)
            logger.warning("extraction failed type=%s error=%s", doc_type, type(exc).__name__)

    return PreparedDocument(
        doc_type=doc_type,
        markdown=redacted.markdown,
        kind=converted.kind,
        pages=converted.pages,
        ocr_pages=converted.ocr_pages,
        redactions=redacted.counts,
        profile=profile,
        job=job,
        extraction_error=error,
    )
