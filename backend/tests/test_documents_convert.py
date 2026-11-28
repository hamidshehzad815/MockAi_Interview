"""Converting resumes and job postings to Markdown. Test files are made up on the fly."""

import logging
import socket

import pytest
from documents_factory import (
    FAKE_EMAIL,
    FAKE_NAME,
    FAKE_PHONE,
    JOB_TEXT,
    RESUME_TEXT,
    make_blank_pdf,
    make_docx,
    make_encrypted_pdf,
    make_scanned_pdf,
    make_text_pdf,
    make_zip_bomb_docx,
)

from app.documents import ocr
from app.documents.convert import (
    MAX_BYTES,
    MAX_CHARS,
    DocumentKind,
    detect_kind,
    to_markdown,
)
from app.documents.errors import (
    DocumentEmpty,
    DocumentError,
    DocumentTooLarge,
    DocumentUnreadable,
    UnsupportedDocument,
)

needs_ocr = pytest.mark.skipif(not ocr.ocr_available(), reason="OCR can't run on this computer")


# --- text formats --------------------------------------------------------------


def test_text_file() -> None:
    doc = to_markdown(RESUME_TEXT.encode(), "resume.txt")
    assert doc.kind is DocumentKind.TEXT
    assert doc.markdown.startswith(FAKE_NAME)
    assert "Backend Developer, Acme Corp" in doc.markdown
    assert doc.pages is None and doc.ocr_pages == 0


def test_markdown_file_keeps_its_headings() -> None:
    doc = to_markdown(JOB_TEXT.encode(), "job.md")
    assert doc.kind is DocumentKind.MARKDOWN
    assert doc.markdown.startswith("# Junior Backend Engineer")


@pytest.mark.parametrize(
    "data",
    [
        RESUME_TEXT.encode("utf-8-sig"),
        RESUME_TEXT.encode("utf-16"),
        (RESUME_TEXT + "\nCafé").encode("cp1252"),
        RESUME_TEXT.replace("\n", "\r\n").encode(),
    ],
)
def test_text_in_other_encodings_and_line_endings(data: bytes) -> None:
    doc = to_markdown(data, "resume.txt")
    assert doc.markdown.startswith(FAKE_NAME)
    assert "\r" not in doc.markdown


def test_blank_lines_are_tidied() -> None:
    doc = to_markdown(b"Line one   \n\n\n\n\nLine two\n\n", "notes.txt")
    assert doc.markdown == "Line one\n\nLine two"


# --- DOCX ----------------------------------------------------------------------


def test_docx_becomes_markdown_with_headings_and_lists() -> None:
    doc = to_markdown(make_docx(), "resume.docx")
    assert doc.kind is DocumentKind.DOCX
    assert doc.markdown.startswith(f"# {FAKE_NAME}")
    assert "## Experience" in doc.markdown
    assert "- Built REST APIs in Python and FastAPI" in doc.markdown
    assert FAKE_EMAIL in doc.markdown  # not escaped (redaction needs the plain text)


def test_zip_bomb_docx_is_refused() -> None:
    with pytest.raises(DocumentTooLarge):
        to_markdown(make_zip_bomb_docx(), "resume.docx")


def test_damaged_docx_is_unreadable() -> None:
    data = make_docx()
    with pytest.raises(DocumentUnreadable, match="damaged"):
        to_markdown(data[: len(data) // 2], "resume.docx")


def test_other_zip_files_are_not_supported() -> None:
    import io
    import zipfile

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("photo.txt", "not a word document")
    with pytest.raises(UnsupportedDocument, match="isn't a Word"):
        to_markdown(out.getvalue(), "resume.docx")


# --- PDF -----------------------------------------------------------------------


def test_text_pdf() -> None:
    doc = to_markdown(make_text_pdf(), "resume.pdf")
    assert doc.kind is DocumentKind.PDF
    assert doc.pages == 1
    assert doc.ocr_pages == 0
    assert doc.markdown.splitlines()[0] == FAKE_NAME
    assert FAKE_PHONE in doc.markdown


def test_pdf_with_too_many_pages_is_refused() -> None:
    with pytest.raises(DocumentTooLarge, match="pages"):
        to_markdown(make_text_pdf(pages=11), "resume.pdf")


def test_password_protected_pdf() -> None:
    with pytest.raises(DocumentUnreadable, match="password"):
        to_markdown(make_encrypted_pdf(), "resume.pdf")


def test_damaged_pdf() -> None:
    with pytest.raises(DocumentUnreadable, match="damaged"):
        to_markdown(b"%PDF-1.7\nthis is not really a pdf", "resume.pdf")


def test_blank_pdf_is_empty() -> None:
    with pytest.raises(DocumentEmpty):
        to_markdown(make_blank_pdf(), "resume.pdf")


# --- type from content, not name -----------------------------------------------


def test_renamed_files_are_detected_by_content() -> None:
    assert detect_kind(make_text_pdf(), "resume.txt") is DocumentKind.PDF
    assert detect_kind(make_docx(), "resume.pdf") is DocumentKind.DOCX
    assert to_markdown(make_docx(), "resume.md").kind is DocumentKind.DOCX


@pytest.mark.parametrize(
    ("data", "message"),
    [
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 100, "Only PDF"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 100, "Old Word"),
    ],
)
def test_unsupported_files(data: bytes, message: str) -> None:
    with pytest.raises(UnsupportedDocument, match=message):
        to_markdown(data, "resume.pdf")


# --- limits --------------------------------------------------------------------


def test_empty_file() -> None:
    with pytest.raises(DocumentEmpty):
        to_markdown(b"", "resume.txt")
    with pytest.raises(DocumentEmpty):
        to_markdown(b"   \n\n  ", "resume.txt")


def test_file_too_large() -> None:
    with pytest.raises(DocumentTooLarge, match="MB"):
        to_markdown(b"a" * (MAX_BYTES + 1), "resume.txt")


def test_too_much_text() -> None:
    with pytest.raises(DocumentTooLarge, match="characters"):
        to_markdown(b"word " * (MAX_CHARS // 4), "resume.txt")


# --- privacy -------------------------------------------------------------------


def test_document_text_never_in_repr_logs_or_errors(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    doc = to_markdown(RESUME_TEXT.encode(), "resume.txt")
    assert FAKE_EMAIL not in repr(doc)
    assert caplog.records

    messages = []
    for data, name in [(make_encrypted_pdf(), "a.pdf"), (b"\x00" + FAKE_EMAIL.encode(), "a.txt")]:
        with pytest.raises(DocumentError) as info:
            to_markdown(data, name)
        messages.append(str(info.value))
    for text in [caplog.text, *messages]:
        assert FAKE_EMAIL not in text
        assert FAKE_NAME not in text


# --- OCR (scanned PDFs) --------------------------------------------------------


@needs_ocr
def test_scanned_pdf_is_read_with_ocr() -> None:
    doc = to_markdown(make_scanned_pdf(), "scan.pdf")
    assert doc.ocr_pages == 1
    assert doc.markdown.splitlines()[0] == FAKE_NAME
    assert "Backend Developer, Acme Corp" in doc.markdown
    assert FAKE_EMAIL in doc.markdown


@needs_ocr
def test_mixed_pdf_reads_text_pages_directly_and_scans_with_ocr() -> None:
    doc = to_markdown(make_scanned_pdf(text_pages=1), "mixed.pdf")
    assert doc.pages == 2
    assert doc.ocr_pages == 1
    assert doc.markdown.startswith("Cover letter")
    assert FAKE_NAME in doc.markdown


@needs_ocr
def test_ocr_never_uses_the_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("OCR tried to use the network")

    monkeypatch.setattr(ocr, "_engine", None)  # load the engine again, from scratch
    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)

    doc = to_markdown(make_scanned_pdf(), "scan.pdf")
    assert doc.ocr_pages == 1


def test_scanned_pdf_without_ocr_gives_a_clear_message(monkeypatch: pytest.MonkeyPatch) -> None:
    def unavailable(page: object) -> str:
        raise ocr.OcrUnavailable("no OCR")

    monkeypatch.setattr(ocr, "read_page", unavailable)
    monkeypatch.setattr(ocr, "ocr_available", lambda: False)
    with pytest.raises(DocumentEmpty, match="text recognition isn't available"):
        to_markdown(make_scanned_pdf(), "scan.pdf")
