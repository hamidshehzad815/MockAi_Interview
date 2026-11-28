"""A fake LLM that answers by request type, for tests where calls can happen in any order
(for example scoring in the background while the interview goes on)."""

from collections import deque
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from app.llm.base import T, validate_json
from app.llm.fake import FakeCall

# A handler is a fixed answer (str, model or exception), a list of them used in order,
# or a function that gets the call and returns one.
Handler = Any


class ScriptedLLM:
    name = "scripted"

    def __init__(self, *, text: Handler = None, model: str = "scripted-1", **by_schema: Handler):
        self.model = model
        self._by_schema = {name: _prepare(h) for name, h in by_schema.items()}
        self._text = _prepare(text)
        self.calls: list[FakeCall] = []

    def on(self, schema_name: str, handler: Handler) -> None:
        self._by_schema[schema_name] = _prepare(handler)

    def calls_for(self, kind_or_schema: str) -> list[FakeCall]:
        return [c for c in self.calls if kind_or_schema in (c.kind, c.schema_name)]

    async def generate_json(
        self, *, system: str, prompt: str, schema: type[T], temperature: float = 0.2
    ) -> T:
        call = FakeCall("json", system, prompt, temperature, schema.__name__)
        self.calls.append(call)
        handler = self._by_schema.get(schema.__name__)
        if handler is None:
            raise RuntimeError(f"ScriptedLLM has no answer for {schema.__name__}")
        answer = _answer(handler, call)
        if isinstance(answer, BaseModel):
            answer = answer.model_dump_json()
        return validate_json(answer, schema)

    async def generate_text(self, *, system: str, prompt: str, temperature: float = 0.7) -> str:
        call = FakeCall("text", system, prompt, temperature)
        self.calls.append(call)
        if self._text is None:
            raise RuntimeError("ScriptedLLM has no text answer")
        answer = _answer(self._text, call)
        return answer


def _prepare(handler: Handler) -> Handler:
    if isinstance(handler, list):
        return deque(handler)
    return handler


def _answer(handler: Handler, call: FakeCall) -> Any:
    if isinstance(handler, deque):
        if not handler:
            raise RuntimeError(f"ScriptedLLM ran out of answers for {call.schema_name or 'text'}")
        answer = handler.popleft()
    elif isinstance(handler, Callable) and not isinstance(handler, type | BaseModel):
        answer = handler(call)
    else:
        answer = handler
    if isinstance(answer, BaseException):
        raise answer
    return answer
