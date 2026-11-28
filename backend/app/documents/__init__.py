"""Resume and job posting handling: convert, redact (both local), then extract."""

from app.documents.convert import ConvertedDocument, DocumentKind, to_markdown
from app.documents.errors import (
    DocumentEmpty,
    DocumentError,
    DocumentTooLarge,
    DocumentUnreadable,
    UnsupportedDocument,
)
from app.documents.pipeline import DocumentType, PreparedDocument, prepare_document
from app.documents.redact import RedactedDocument, RedactionKind, redact

__all__ = [
    "ConvertedDocument",
    "DocumentEmpty",
    "DocumentError",
    "DocumentKind",
    "DocumentTooLarge",
    "DocumentType",
    "DocumentUnreadable",
    "PreparedDocument",
    "RedactedDocument",
    "RedactionKind",
    "UnsupportedDocument",
    "prepare_document",
    "redact",
    "to_markdown",
]
