"""Turn an uploaded resume or job posting into Markdown, on this computer.

- PDF: the text layer is read per page with pypdfium2; pages without text (scans) go
  through OCR.
- DOCX: mammoth (Word → HTML) + markdownify (HTML → Markdown). Images are dropped.
- MD / TXT: decoded as text.

The type is decided from the file's content, not its name. Documents are untrusted, so
size, page and character limits apply, and zip bombs are refused. The original bytes are
never written to disk.
"""

import io
import logging
import re
import zipfile
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import PurePath

from app.documents import ocr
from app.documents.errors import (
    DocumentEmpty,
    DocumentTooLarge,
    DocumentUnreadable,
    UnsupportedDocument,
)

logger = logging.getLogger(__name__)

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 10
MAX_CHARS = 50_000
MAX_DOCX_UNZIPPED = 30 * 1024 * 1024
SCANNED_PAGE_MIN_CHARS = 25  # fewer visible characters than this: treat the page as a scan

MARKDOWN_EXTENSIONS = {".md", ".markdown"}


class DocumentKind(StrEnum):
    PDF = "pdf"
    DOCX = "docx"
    MARKDOWN = "markdown"
    TEXT = "text"


@dataclass(frozen=True)
class ConvertedDocument:
    markdown: str = field(repr=False)  # may hold personal details: never in repr/logs
    kind: DocumentKind
    pages: int | None = None  # PDFs only
    ocr_pages: int = 0  # how many pages needed text recognition (slower)


def to_markdown(data: bytes, filename: str) -> ConvertedDocument:
    if not data:
        raise DocumentEmpty("The file is empty")
    if len(data) > MAX_BYTES:
        raise DocumentTooLarge(f"The file is larger than {MAX_BYTES // (1024 * 1024)} MB")

    kind = detect_kind(data, filename)
    pages: int | None = None
    ocr_pages = 0
    if kind is DocumentKind.PDF:
        text, pages, ocr_pages = _pdf_to_text(data)
    elif kind is DocumentKind.DOCX:
        text = _docx_to_markdown(data)
    else:
        text = _decode_text(data)

    markdown = _tidy(text)
    if not markdown:
        hint = ""
        if kind is DocumentKind.PDF and not ocr.ocr_available():
            hint = " (it may be a scan, and text recognition isn't available on this computer)"
        raise DocumentEmpty(f"No text was found in the file{hint}")
    if len(markdown) > MAX_CHARS:
        raise DocumentTooLarge(f"The document has more than {MAX_CHARS:,} characters of text")

    logger.debug(
        "converted kind=%s pages=%s ocr_pages=%d chars=%d", kind, pages, ocr_pages, len(markdown)
    )
    return ConvertedDocument(markdown=markdown, kind=kind, pages=pages, ocr_pages=ocr_pages)


# --- file type -------------------------------------------------------------------


def detect_kind(data: bytes, filename: str) -> DocumentKind:
    """Decide the type from the content. The name only separates Markdown from plain text."""
    head = data[:8192]
    if b"%PDF-" in data[:1024]:
        return DocumentKind.PDF
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                is_docx = "word/document.xml" in archive.namelist()
        except zipfile.BadZipFile:
            raise DocumentUnreadable("The file is damaged") from None
        if is_docx:
            return DocumentKind.DOCX
        raise UnsupportedDocument("This zip-based file isn't a Word (.docx) document")
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        raise UnsupportedDocument("Old Word (.doc) files aren't supported. Save it as .docx or PDF")
    if _looks_binary(head):
        raise UnsupportedDocument("Only PDF, Word (.docx), Markdown and text files are supported")
    if PurePath(filename).suffix.lower() in MARKDOWN_EXTENSIONS:
        return DocumentKind.MARKDOWN
    return DocumentKind.TEXT


def _looks_binary(head: bytes) -> bool:
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):  # UTF-16 text
        return False
    return b"\x00" in head


# --- PDF ---------------------------------------------------------------------------


def _pdf_to_text(data: bytes) -> tuple[str, int, int]:
    import pypdfium2 as pdfium

    try:
        document = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise DocumentUnreadable(
                "The PDF is protected with a password. Remove the password and try again"
            ) from None
        raise DocumentUnreadable("The PDF is damaged or not a real PDF") from None

    try:
        page_count = len(document)
        if page_count > MAX_PAGES:
            raise DocumentTooLarge(f"The PDF has more than {MAX_PAGES} pages")
        parts: list[str] = []
        ocr_pages = 0
        for index in range(page_count):
            page = document[index]
            try:
                text = _page_text(page)
                if _visible_chars(text) < SCANNED_PAGE_MIN_CHARS:
                    scanned = _ocr_page(page)
                    if _visible_chars(scanned) > _visible_chars(text):
                        text = scanned
                        ocr_pages += 1
                parts.append(text)
            finally:
                page.close()
    finally:
        document.close()
    return "\n\n".join(parts), page_count, ocr_pages


def _page_text(page: object) -> str:
    textpage = page.get_textpage()  # type: ignore[attr-defined]
    try:
        return textpage.get_text_range()
    finally:
        textpage.close()


def _ocr_page(page: object) -> str:
    try:
        return ocr.read_page(page)
    except ocr.OcrUnavailable:
        return ""


def _visible_chars(text: str) -> int:
    return sum(1 for ch in text if not ch.isspace())


# --- DOCX --------------------------------------------------------------------------


def _docx_to_markdown(data: bytes) -> str:
    import mammoth
    from markdownify import markdownify

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(info.file_size for info in archive.infolist()) > MAX_DOCX_UNZIPPED:
                raise DocumentTooLarge("The Word document is too large once unpacked")
    except zipfile.BadZipFile:
        raise DocumentUnreadable("The Word document is damaged") from None

    no_images = mammoth.images.img_element(lambda image: {"src": ""})
    try:
        html = mammoth.convert_to_html(io.BytesIO(data), convert_image=no_images).value
    except Exception:  # mammoth raises many kinds of errors for broken files
        raise DocumentUnreadable("The Word document is damaged") from None
    return markdownify(
        html,
        heading_style="ATX",
        bullets="-",
        strip=["img"],
        escape_underscores=False,
        escape_asterisks=False,
    )


# --- text --------------------------------------------------------------------------


def _decode_text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


_BLANK_RUNS = re.compile(r"\n{3,}")


def _tidy(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\f", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    return _BLANK_RUNS.sub("\n\n", text).strip()
