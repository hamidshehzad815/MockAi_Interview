"""Tuned topics: a guide per common topic (key areas, what each level should show, what
strong answers include). The planner uses the guide to write better questions and
rubrics. Any other topic still works, but is marked "less tested"."""

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

GUIDES_DIR = Path(__file__).resolve().parent / "guides"


@dataclass(frozen=True)
class TunedTopic:
    slug: str  # also the guide's file name
    title: str
    # Phrases that mean this topic (matched as whole words, ignoring case and punctuation).
    aliases: tuple[str, ...]

    @property
    def guide(self) -> str:
        return load_guide(self.slug)


# Checked in this order: the first match wins.
TUNED_TOPICS: tuple[TunedTopic, ...] = (
    TunedTopic(
        "general_behavioral",
        "General behavioral",
        ("behavioral", "behavioural", "general interview", "soft skills", "hr interview"),
    ),
    TunedTopic(
        "backend_developer",
        "Backend developer",
        (
            "backend",
            "back end",
            "server side",
            "api developer",
            "api engineer",
            "django developer",
            "fastapi developer",
            "node js developer",
            "spring developer",
        ),
    ),
    TunedTopic(
        "frontend_developer",
        "Frontend developer",
        (
            "frontend",
            "front end",
            "react developer",
            "react engineer",
            "vue developer",
            "angular developer",
            "ui developer",
            "ui engineer",
        ),
    ),
    TunedTopic(
        "data_analyst",
        "Data analyst",
        ("data analyst", "data analytics", "bi analyst", "business intelligence", "sql analyst"),
    ),
    TunedTopic(
        "product_manager",
        "Product manager",
        ("product manager", "product management", "product owner", "pm"),
    ),
)


def _words(text: str) -> str:
    return " " + " ".join(re.sub(r"[^a-z0-9]+", " ", text.casefold()).split()) + " "


def find_topic(topic: str) -> TunedTopic | None:
    """The tuned topic that `topic` means, or None if it isn't one of them."""
    words = _words(topic)
    for tuned in TUNED_TOPICS:
        if any(_words(alias) in words for alias in tuned.aliases):
            return tuned
    return None


@lru_cache
def load_guide(slug: str) -> str:
    path = GUIDES_DIR / f"{slug}.md"
    if path.parent != GUIDES_DIR or not path.is_file():
        raise FileNotFoundError(f"No topic guide named {slug!r}")
    return path.read_text(encoding="utf-8").strip()
