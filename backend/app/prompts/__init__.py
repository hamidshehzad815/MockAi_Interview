"""Prompt templates, kept as Markdown files next to this module and versioned with the code."""

from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent


@lru_cache
def load_prompt(name: str) -> str:
    """The text of `<name>.md` in this folder."""
    path = PROMPTS_DIR / f"{name}.md"
    if path.parent != PROMPTS_DIR or not path.is_file():
        raise FileNotFoundError(f"No prompt named {name!r}")
    return path.read_text(encoding="utf-8").strip()


def wrap_document(text: str) -> str:
    """Put user-provided text between clear markers, so the model treats it as data."""
    return f"<document>\n{text}\n</document>"
