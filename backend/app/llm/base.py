"""The interface every LLM provider follows, plus the shared JSON check."""

import re
from typing import Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ValidationError

from app.llm.errors import LLMInvalidOutput

T = TypeVar("T", bound=BaseModel)


@runtime_checkable
class LLMProvider(Protocol):
    """What the rest of the app uses to talk to an LLM, whichever provider is behind it."""

    name: str
    model: str

    async def generate_json(
        self, *, system: str, prompt: str, schema: type[T], temperature: float = 0.2
    ) -> T:
        """Ask for JSON matching `schema` and return it as a validated `schema` instance.

        Raises an `LLMError` subclass on failure (`LLMInvalidOutput` for bad JSON).
        """
        ...

    async def generate_text(self, *, system: str, prompt: str, temperature: float = 0.7) -> str:
        """Ask for a plain-text answer."""
        ...


# Some models wrap JSON in a Markdown code block (```json ... ```), so strip it if present.
_CODE_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


def validate_json(raw: str, schema: type[T]) -> T:
    """Parse the model's raw text into `schema`, or raise `LLMInvalidOutput`.

    The error message names the schema and the number of problems, but never includes
    the raw output, which may contain the user's answers.
    """
    match = _CODE_FENCE.match(raw)
    text = match.group(1) if match else raw
    try:
        return schema.model_validate_json(text)
    except ValidationError as exc:
        raise LLMInvalidOutput(
            f"Model output did not match {schema.__name__} ({exc.error_count()} problem(s))"
        ) from None
