"""Upload a resume or job posting: converted and redacted here, then (with an LLM set up)
the profile or requirements are extracted. Nothing is saved; the screen shows the result
for review and sends it back when the interview starts."""

from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import BaseModel

from app.api.services import ServicesDep
from app.documents import DocumentKind, DocumentTooLarge, DocumentType, prepare_document
from app.documents.convert import MAX_BYTES
from app.llm import LLMNotConfigured, LLMProvider
from app.models import CandidateProfile, JobRequirements

router = APIRouter()

NO_LLM = "No LLM is set up, so nothing was extracted. You can still use the text."
MAX_NAMES = 10


class DocumentOut(BaseModel):
    doc_type: DocumentType
    markdown: str  # redacted
    kind: DocumentKind
    pages: int | None
    ocr_pages: int
    redactions: dict[str, int]  # how many of each kind were removed (never the values)
    profile: CandidateProfile | None = None
    job: JobRequirements | None = None
    extraction_error: str | None = None


@router.post("/documents")
async def upload_document(
    services: ServicesDep,
    file: Annotated[UploadFile, File()],
    doc_type: Annotated[DocumentType, Form()],
    known_names: Annotated[str, Form(max_length=500)] = "",
) -> DocumentOut:
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise DocumentTooLarge(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB")
    names = [n.strip() for n in known_names.replace(",", "\n").splitlines() if n.strip()]

    llm: LLMProvider | None
    try:
        llm = services.llm()
    except LLMNotConfigured:
        llm = None
    prepared = await prepare_document(
        data, file.filename or "document", doc_type, llm, known_names=names[:MAX_NAMES]
    )
    return DocumentOut(
        doc_type=prepared.doc_type,
        markdown=prepared.markdown,
        kind=prepared.kind,
        pages=prepared.pages,
        ocr_pages=prepared.ocr_pages,
        redactions={kind.value: count for kind, count in prepared.redactions.items()},
        profile=prepared.profile,
        job=prepared.job,
        extraction_error=prepared.extraction_error if llm is not None else NO_LLM,
    )
