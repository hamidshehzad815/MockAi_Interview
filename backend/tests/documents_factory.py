"""Test documents built on the fly from a made-up person. No real resume is ever stored."""

import io
import zipfile

FAKE_NAME = "Alex Testperson"
FAKE_EMAIL = "alex.testperson@example.com"
FAKE_PHONE = "+92 300 1234567"
FAKE_LINK = "linkedin.com/in/alex-testperson"
FAKE_ADDRESS = "12 Example Street, Lahore 54000"

RESUME_LINES = [
    FAKE_NAME,
    f"{FAKE_EMAIL} | {FAKE_PHONE} | {FAKE_LINK}",
    FAKE_ADDRESS,
    "",
    "Experience",
    "Backend Developer, Acme Corp (2023 - 2025)",
    "- Built REST APIs in Python and FastAPI used by 20,000 users",
    "- Cut database query time by 40% with better indexes",
    "",
    "Skills",
    "Python, FastAPI, PostgreSQL, Docker",
    "",
    "Education",
    "BS Computer Science, Example University (2019 - 2023)",
]
RESUME_TEXT = "\n".join(RESUME_LINES)

JOB_TEXT = """# Junior Backend Engineer

We are hiring a junior backend engineer.

## Must have
- Python
- REST APIs
- SQL

## Nice to have
- Docker
- Cloud experience

## Responsibilities
- Build and maintain APIs
- Write tests
"""


def make_text_pdf(lines: list[str] = RESUME_LINES, pages: int = 1) -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_font("Helvetica", size=12)
    for _ in range(pages):
        pdf.add_page()
        for line in lines:
            pdf.cell(0, 8, line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


def make_blank_pdf() -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.add_page()
    return bytes(pdf.output())


def make_encrypted_pdf() -> bytes:
    from fpdf import FPDF

    pdf = FPDF()
    pdf.set_encryption(owner_password="owner-secret", user_password="user-secret")
    pdf.set_font("Helvetica", size=12)
    pdf.add_page()
    pdf.cell(0, 8, "Secret resume")
    return bytes(pdf.output())


def make_scanned_pdf(text_pages: int = 0) -> bytes:
    """A PDF whose page is only a picture of the resume (like a scan), after `text_pages`
    normal text pages."""
    import pypdfium2 as pdfium
    from PIL import Image

    page_image = pdfium.PdfDocument(make_text_pdf())[0].render(scale=3).to_pil().convert("RGB")
    images: list[Image.Image] = [page_image]
    out = io.BytesIO()
    if text_pages:
        # Join text pages and the scanned page into one mixed PDF.
        scanned = io.BytesIO()
        page_image.save(scanned, format="PDF", resolution=216)
        mixed = pdfium.PdfDocument.new()
        text_doc = pdfium.PdfDocument(make_text_pdf(["Cover letter", "I like APIs."], text_pages))
        mixed.import_pages(text_doc)
        mixed.import_pages(pdfium.PdfDocument(scanned.getvalue()))
        mixed.save(out)
        return out.getvalue()
    images[0].save(out, format="PDF", resolution=216)
    return out.getvalue()


def make_docx(lines: list[str] = RESUME_LINES) -> bytes:
    import docx

    document = docx.Document()
    document.add_heading(lines[0], level=1)
    for line in lines[1:]:
        if line.startswith("- "):
            document.add_paragraph(line[2:], style="List Bullet")
        elif line in {"Experience", "Skills", "Education"}:
            document.add_heading(line, level=2)
        elif line:
            document.add_paragraph(line)
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def make_zip_bomb_docx() -> bytes:
    """A small file that would expand to a huge one (a 'zip bomb')."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
        archive.writestr("word/media/huge.bin", b"\0" * (120 * 1024 * 1024))
    return out.getvalue()
