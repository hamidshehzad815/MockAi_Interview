"""A fake LLM provider for tests: returns prepared answers, no network, no key."""

from collections import deque
from dataclasses import dataclass

from pydantic import BaseModel

from app.llm.base import T, validate_json

FakeResponse = str | BaseModel | Exception


@dataclass(frozen=True)
class FakeCall:
    """One recorded call, so tests can check what was sent."""

    kind: str  # "json" or "text"
    system: str
    prompt: str
    temperature: float
    schema_name: str | None = None


class FakeProvider:
    """Returns queued responses in order.

    A response can be raw text (checked like real model output), a Pydantic object
    (sent back as its JSON), or an exception (raised, to test error handling).
    """

    name = "fake"

    def __init__(self, *responses: FakeResponse, model: str = "fake-model") -> None:
        self.model = model
        self._responses: deque[FakeResponse] = deque(responses)
        self.calls: list[FakeCall] = []

    def queue(self, *responses: FakeResponse) -> None:
        self._responses.extend(responses)

    def _next(self) -> str:
        if not self._responses:
            raise RuntimeError("FakeProvider has no prepared response left")
        response = self._responses.popleft()
        if isinstance(response, Exception):
            raise response
        if isinstance(response, BaseModel):
            return response.model_dump_json()
        return response

    async def generate_json(
        self, *, system: str, prompt: str, schema: type[T], temperature: float = 0.2
    ) -> T:
        self.calls.append(FakeCall("json", system, prompt, temperature, schema.__name__))
        return validate_json(self._next(), schema)

    async def generate_text(self, *, system: str, prompt: str, temperature: float = 0.7) -> str:
        self.calls.append(FakeCall("text", system, prompt, temperature))
        return self._next()
