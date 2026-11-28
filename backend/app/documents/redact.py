"""Remove personal details from a document, on this computer, before any LLM sees it.

Rules (patterns) find emails, links, phone numbers and street addresses. Names come from
the top line of a resume and from names the user types in. Each one is replaced with a
label the LLM still understands: [NAME], [EMAIL], [PHONE], [LINK], [ADDRESS].

What the interview needs is kept: companies, job titles, schools, skills, dates, numbers.
Rules can miss things, so the user reviews the result before the interview starts.
"""

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from enum import StrEnum


class RedactionKind(StrEnum):
    NAME = "name"
    EMAIL = "email"
    PHONE = "phone"
    LINK = "link"
    ADDRESS = "address"

    @property
    def label(self) -> str:
        return f"[{self.value.upper()}]"


@dataclass(frozen=True)
class RedactedDocument:
    markdown: str = field(repr=False)
    # How many of each kind were removed. Never the removed values themselves.
    counts: dict[RedactionKind, int] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def redact(
    markdown: str, *, known_names: Iterable[str] = (), detect_name: bool = False
) -> RedactedDocument:
    """`detect_name`: treat the first line as the person's name (for resumes, not job posts)."""
    counts: dict[RedactionKind, int] = {}
    names = [n for n in (_clean_name(n) for n in known_names) if n]
    if detect_name:
        top = _name_from_top_line(markdown)
        if top and top.casefold() not in {n.casefold() for n in names}:
            names.append(top)

    text = markdown
    text = _sub(EMAIL, RedactionKind.EMAIL, text, counts)
    for pattern in LINKS:
        text = _sub(pattern, RedactionKind.LINK, text, counts)
    text = _sub_phones(text, counts)
    text = _in_header(text, lambda line: _sub(HEADER_LINK, RedactionKind.LINK, line, counts))
    text = _in_header(text, lambda line: _sub_address_line(line, counts))
    text = _sub_names(names, text, counts)
    return RedactedDocument(markdown=text, counts=counts)


# --- emails and links ------------------------------------------------------------

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")

_TLDS = (
    "com|net|org|io|dev|me|app|ai|co|info|xyz|tech|site|page|blog|online|"
    "pk|in|uk|us|ca|au|de|fr|nl|ae|sa|eu|edu"
)
_URL_TAIL = r"[^\s<>()\[\]|,;\"']*[^\s<>()\[\]|,;\"'.!?:]"
_BARE_DOMAIN = rf"(?<![\w@./-])(?:[a-z0-9-]+\.)+(?:{_TLDS})\b"
LINKS = [
    re.compile(rf"\bhttps?://{_URL_TAIL}", re.IGNORECASE),
    re.compile(rf"\bwww\.{_URL_TAIL}", re.IGNORECASE),
    # Bare domain with a path, anywhere: linkedin.com/in/x, github.com/x
    re.compile(rf"{_BARE_DOMAIN}/{_URL_TAIL}"),
]
# Bare domain without a path ("alex.dev"): only in the header, so tool names in the
# body such as "socket.io" are kept.
HEADER_LINK = re.compile(rf"{_BARE_DOMAIN}(?!/)")


def _sub(pattern: re.Pattern[str], kind: RedactionKind, text: str, counts: dict) -> str:
    text, n = pattern.subn(kind.label, text)
    if n:
        counts[kind] = counts.get(kind, 0) + n
    return text


# --- phone numbers ---------------------------------------------------------------

# Digits with spaces, dots, dashes or brackets between them; checked by digit count below.
PHONE = re.compile(r"(?<![\w+])\+?\(?\d[\d \t().-]{6,}\d(?![\w])")
PHONE_DIGITS = range(9, 16)  # 9–15 digits: real phone numbers, not years or amounts


def _sub_phones(text: str, counts: dict) -> str:
    def replace(match: re.Match[str]) -> str:
        if sum(ch.isdigit() for ch in match.group(0)) not in PHONE_DIGITS:
            return match.group(0)
        counts[RedactionKind.PHONE] = counts.get(RedactionKind.PHONE, 0) + 1
        return RedactionKind.PHONE.label

    return PHONE.sub(replace, text)


# --- addresses (only in the header, where resumes put contact details) -----------

HEADER_LINES = 10
_STREET_WORDS = (
    r"Street|St|Road|Rd|Avenue|Ave|Lane|Ln|Boulevard|Blvd|Drive|Dr|Way|Court|Ct|"
    r"Place|Pl|Block|Sector|Phase|Town|Colony"
)
ADDRESS_PARTS = [
    # "House 12, ...", "Flat #4 ...", "Apt. 7 ..."
    re.compile(r"\b(?:House|Flat|Apartment|Apt|Plot|Suite)\.?\s*(?:No\.?|#)?\s*\d+[^\n|]*"),
    # "12 Example Street, Lahore 54000" (to the end of the line or the next "|")
    re.compile(rf"\b\d+[A-Za-z]?,?\s+(?:[A-Z][\w'.-]*\s+){{0,4}}(?:{_STREET_WORDS})\b\.?[^\n|]*"),
    # UK-style postcode: "SW1A 1AA"
    re.compile(r"\b[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}\b"),
]


def _sub_address_line(line: str, counts: dict) -> str:
    for pattern in ADDRESS_PARTS:
        line = _sub(pattern, RedactionKind.ADDRESS, line, counts)
    return line


def _in_header(text: str, change: Callable[[str], str]) -> str:
    """Apply `change` to the first HEADER_LINES non-empty lines only."""
    lines = text.split("\n")
    seen = 0
    for index, line in enumerate(lines):
        if not line.strip():
            continue
        seen += 1
        if seen > HEADER_LINES:
            break
        lines[index] = change(line)
    return "\n".join(lines)


# --- names -----------------------------------------------------------------------

_NOT_NAME_WORDS = {
    "resume", "cv", "curriculum", "vitae", "profile", "summary", "contact", "about",
    "engineer", "developer", "manager", "analyst", "designer", "scientist", "intern",
    "senior", "junior", "lead", "software", "backend", "frontend", "data", "product",
}  # fmt: skip
_NAME_WORD = re.compile(r"^[A-Z][a-zA-Z'’.-]*$")


def _clean_name(name: str) -> str:
    return " ".join(name.split())


def _name_from_top_line(markdown: str) -> str | None:
    """The first line, if it looks like a person's name (2–4 capitalised words)."""
    for line in markdown.split("\n"):
        line = line.strip().lstrip("#").strip().strip("*_").strip()
        if not line:
            continue
        words = line.split()
        if not 2 <= len(words) <= 4 or len(line) > 40:
            return None
        if not all(_NAME_WORD.match(w) for w in words):
            return None
        if any(w.casefold().strip(".") in _NOT_NAME_WORDS for w in words):
            return None
        return line
    return None


def _sub_names(names: list[str], text: str, counts: dict) -> str:
    label = RedactionKind.NAME.label
    for name in sorted(names, key=len, reverse=True):
        # The full name in any capitalisation, with any spacing between the words.
        full = r"\s+".join(re.escape(part) for part in name.split())
        text = _sub(
            re.compile(rf"(?<!\w){full}(?!\w)", re.IGNORECASE), RedactionKind.NAME, text, counts
        )
        # Single parts ("Alex"), written as in the name, so common words aren't hit.
        for part in name.split():
            if len(part.strip(".")) >= 3:
                pattern = re.compile(rf"(?<!\w){re.escape(part)}(?!\w)")
                text = _sub(pattern, RedactionKind.NAME, text, counts)
    # "[NAME] [NAME]" from parts next to each other: one label is enough
    return re.sub(rf"{re.escape(label)}(?:[ \t]+{re.escape(label)})+", label, text)
