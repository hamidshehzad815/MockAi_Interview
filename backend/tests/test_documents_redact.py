"""Removing personal details before any LLM sees a document."""

import pytest
from documents_factory import (
    FAKE_ADDRESS,
    FAKE_EMAIL,
    FAKE_LINK,
    FAKE_NAME,
    FAKE_PHONE,
    JOB_TEXT,
    RESUME_TEXT,
)

from app.documents.redact import RedactionKind, redact

BODY_PADDING = "\n".join(f"Line {n} of the work history." for n in range(12))


def test_fake_resume_loses_every_personal_detail_and_keeps_the_rest() -> None:
    result = redact(RESUME_TEXT, detect_name=True)
    text = result.markdown
    for secret in [FAKE_NAME, FAKE_EMAIL, FAKE_PHONE, FAKE_LINK, FAKE_ADDRESS, "Alex", "Lahore"]:
        assert secret not in text
    for kept in [
        "Backend Developer, Acme Corp (2023 - 2025)",
        "20,000 users",
        "40%",
        "Python, FastAPI, PostgreSQL, Docker",
        "BS Computer Science, Example University (2019 - 2023)",
    ]:
        assert kept in text
    assert text.splitlines()[:3] == ["[NAME]", "[EMAIL] | [PHONE] | [LINK]", "[ADDRESS]"]
    assert result.counts == {kind: 1 for kind in RedactionKind}
    assert result.total == 5


def test_repr_never_shows_the_text() -> None:
    assert "Acme" not in repr(redact(RESUME_TEXT))


# --- emails --------------------------------------------------------------------


@pytest.mark.parametrize(
    "email", ["a.b@example.com", "first_last+jobs@mail.co.uk", "X99@sub.domain.io"]
)
def test_emails(email: str) -> None:
    assert redact(f"Mail me at {email}.").markdown == "Mail me at [EMAIL]."


# --- phones --------------------------------------------------------------------


@pytest.mark.parametrize(
    "phone",
    [
        "+92 300 1234567",
        "+923001234567",
        "0300-1234567",
        "0300 1234567",
        "(555) 123-4567",
        "+1 (555) 123-4567",
        "555.123.4567",
        "+44 20 7946 0958",
    ],
)
def test_phone_formats(phone: str) -> None:
    assert redact(f"Phone: {phone} (mobile)").markdown == "Phone: [PHONE] (mobile)"


@pytest.mark.parametrize(
    "text",
    [
        "Acme Corp (2019 - 2023)",
        "2019-2023",
        "Served 20,000 users",
        "Cut costs by 40% in 2024",
        "GPA 3.85 / 4.00",
        "Version 1.2.3",
        "Order 12345",
    ],
)
def test_years_and_numbers_are_not_phones(text: str) -> None:
    assert redact(text).markdown == text


# --- links ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "link",
    [
        "https://github.com/alex-testperson",
        "http://alex.dev",
        "www.alex-portfolio.com/projects",
        "linkedin.com/in/alex-testperson",
        "github.com/alex",
    ],
)
def test_links_anywhere(link: str) -> None:
    text = f"{BODY_PADDING}\nSee {link}, thanks."
    assert redact(text).markdown.endswith("See [LINK], thanks.")


def test_markdown_link_target_is_removed_but_its_text_is_kept() -> None:
    assert redact("[My portfolio](https://alex.dev/work)").markdown == "[My portfolio]([LINK])"


def test_tool_names_that_look_like_domains_are_kept_in_the_body() -> None:
    text = f"{BODY_PADDING}\nBuilt chat with socket.io and Node.js, ASP.NET too."
    assert redact(text).markdown == text


def test_bare_domain_in_the_header_is_removed() -> None:
    assert redact("Alex\nalex.dev").markdown == "Alex\n[LINK]"


# --- addresses -----------------------------------------------------------------


@pytest.mark.parametrize(
    "address",
    [
        "12 Example Street, Lahore 54000",
        "221B Baker St, London",
        "House 12, Street 5, F-7, Islamabad",
        "Flat #4, Green Avenue",
        "742 Evergreen Terrace Road, Springfield",
    ],
)
def test_addresses_in_the_header(address: str) -> None:
    result = redact(f"Alex Testperson\n{address}\nalex@example.com")
    assert result.markdown.splitlines()[1] == "[ADDRESS]"


def test_address_part_after_a_separator() -> None:
    line = "alex@example.com | 12 Example Street, Lahore"
    assert redact(line).markdown == "[EMAIL] | [ADDRESS]"


def test_address_rules_dont_touch_the_body() -> None:
    text = f"{BODY_PADDING}\nShipped 3 Drive integrations on Main Street projects."
    assert redact(text).markdown == text


# --- names ---------------------------------------------------------------------


def test_name_from_the_top_line_is_removed_everywhere() -> None:
    text = "# Alex Testperson\n\nALEX TESTPERSON led the team. Alex's code. Testperson wrote it."
    assert redact(text, detect_name=True).markdown == (
        "# [NAME]\n\n[NAME] led the team. [NAME]'s code. [NAME] wrote it."
    )


def test_typed_name_is_removed_even_if_not_at_the_top() -> None:
    text = "Resume\nWorked with Sara Example on billing. sara   example reviewed it."
    result = redact(text, known_names=["  Sara   Example "])
    assert result.markdown == "Resume\nWorked with [NAME] on billing. [NAME] reviewed it."
    assert result.counts[RedactionKind.NAME] == 2


@pytest.mark.parametrize(
    "top_line",
    [
        "Senior Software Engineer",
        "Curriculum Vitae",
        "Resume",
        "Profile Summary",
        "Python Developer 2025",
        "alex testperson",  # not capitalised: not treated as a name
    ],
)
def test_top_line_that_isnt_a_name_is_kept(top_line: str) -> None:
    text = f"{top_line}\nSkills: Python"
    assert redact(text, detect_name=True).markdown == text


def test_short_name_parts_and_common_words_are_safe() -> None:
    result = redact("We will ship it. Will led.", known_names=["Will Li"])
    # "Will" (capitalised, as in the name) is removed; "will" and the 2-letter part stay
    assert result.markdown == "We will ship it. [NAME] led."


def test_job_posting_title_is_not_treated_as_a_name() -> None:
    result = redact(JOB_TEXT)  # detect_name is off for job postings
    assert result.markdown == JOB_TEXT
    assert result.total == 0
