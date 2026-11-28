"""Document errors. Messages are safe to show to users and never contain document text."""


class DocumentError(Exception):
    """Base for all document problems."""


class UnsupportedDocument(DocumentError):
    """Not a PDF, DOCX, Markdown or text file."""


class DocumentTooLarge(DocumentError):
    """Too many bytes, pages or characters."""


class DocumentUnreadable(DocumentError):
    """Broken, or protected with a password."""


class DocumentEmpty(DocumentError):
    """No text could be found."""
