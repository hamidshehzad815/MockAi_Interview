"""Gemini provider tests. A stand-in client replaces the SDK: no network, no key used."""

import asyncio
import logging
from collections import deque
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

import httpx2
import pytest
from google.genai import errors as genai_errors
from pydantic import BaseModel

from app.llm.base import LLMProvider
from app.llm.errors import (
    LLMAuthError,
    LLMError,
    LLMInvalidOutput,
    LLMNotConfigured,
    LLMRateLimited,
    LLMUnavailable,
)
from app.llm.gemini import GeminiProvider

pytestmark = pytest.mark.anyio

FAKE_KEY = "test-key-123-not-real"
PROMPT = "My private answer: I left my last job because of my manager."
GOOD_JSON = '{"text": "What is a REST API?", "difficulty": 2}'


class Question(BaseModel):
    text: str
    difficulty: int


@dataclass
class Slow:
    """An outcome that takes `seconds` before answering (to trigger the timeout)."""

    seconds: float


def api_error(code: int, status: str, message: str = "") -> genai_errors.APIError:
    body = {"error": {"code": code, "status": status, "message": message}}
    cls = genai_errors.ServerError if code >= 500 else genai_errors.ClientError
    return cls(code, body)


class StubModels:
    def __init__(self, outcomes: list[Any]) -> None:
        self.outcomes = deque(outcomes)
        self.requests: list[dict[str, Any]] = []

    async def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.requests.append({"model": model, "contents": contents, "config": config})
        outcome = self.outcomes.popleft()
        if isinstance(outcome, BaseException):
            raise outcome
        if isinstance(outcome, Slow):
            await asyncio.sleep(outcome.seconds)
            return SimpleNamespace(text=GOOD_JSON, candidates=None)
        return SimpleNamespace(text=outcome, candidates=None)


def make_provider(*outcomes: Any, timeout_s: float = 5.0) -> tuple[GeminiProvider, StubModels]:
    models = StubModels(list(outcomes))
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    provider = GeminiProvider(
        api_key=FAKE_KEY,
        model="gemini-test",
        client=client,
        timeout_s=timeout_s,
        retry_delay_s=0,
    )
    return provider, models


# --- setup ---------------------------------------------------------------------


def test_follows_the_shared_interface() -> None:
    provider, _ = make_provider()
    assert isinstance(provider, LLMProvider)


def test_blank_key_is_not_configured() -> None:
    with pytest.raises(LLMNotConfigured):
        GeminiProvider(api_key="  ", model="gemini-test")


def test_real_client_builds_without_network_and_hides_key() -> None:
    provider = GeminiProvider(api_key=FAKE_KEY, model="gemini-test")
    assert FAKE_KEY not in repr(provider)
    assert FAKE_KEY not in str(provider)


# --- success -------------------------------------------------------------------


async def test_json_success_uses_native_structured_output() -> None:
    provider, models = make_provider(GOOD_JSON)
    q = await provider.generate_json(
        system="You write interview questions.", prompt=PROMPT, schema=Question, temperature=0.3
    )
    assert q == Question(text="What is a REST API?", difficulty=2)

    sent = models.requests[0]
    assert sent["model"] == "gemini-test"
    assert sent["contents"] == PROMPT
    config = sent["config"]
    assert config.system_instruction == "You write interview questions."
    assert config.temperature == 0.3
    assert config.response_mime_type == "application/json"
    assert config.response_schema is Question


async def test_text_success() -> None:
    provider, models = make_provider("Hello, welcome to the interview.")
    text = await provider.generate_text(system="Be neutral.", prompt="Greet the candidate.")
    assert text == "Hello, welcome to the interview."
    assert models.requests[0]["config"].response_mime_type is None


# --- broken output: 1 retry ----------------------------------------------------


async def test_invalid_json_is_retried_once_then_succeeds() -> None:
    provider, models = make_provider("not json", GOOD_JSON)
    q = await provider.generate_json(system="s", prompt="p", schema=Question)
    assert q.difficulty == 2
    assert len(models.requests) == 2


async def test_invalid_json_twice_raises_invalid_output() -> None:
    provider, models = make_provider("not json", '{"text": "no difficulty"}')
    with pytest.raises(LLMInvalidOutput):
        await provider.generate_json(system="s", prompt="p", schema=Question)
    assert len(models.requests) == 2


async def test_empty_answer_is_retried_then_raises_invalid_output() -> None:
    provider, models = make_provider("", "   ")
    with pytest.raises(LLMInvalidOutput, match="empty"):
        await provider.generate_text(system="s", prompt="p")
    assert len(models.requests) == 2


# --- rate limit / server / network: up to 2 retries ----------------------------


async def test_rate_limit_is_retried_then_succeeds() -> None:
    limit = api_error(429, "RESOURCE_EXHAUSTED", "quota")
    provider, models = make_provider(limit, limit, GOOD_JSON)
    q = await provider.generate_json(system="s", prompt="p", schema=Question)
    assert q.difficulty == 2
    assert len(models.requests) == 3


async def test_rate_limit_three_times_raises_rate_limited() -> None:
    limit = api_error(429, "RESOURCE_EXHAUSTED", "quota")
    provider, models = make_provider(limit, limit, limit)
    with pytest.raises(LLMRateLimited):
        await provider.generate_text(system="s", prompt="p")
    assert len(models.requests) == 3


async def test_server_error_raises_unavailable_after_retries() -> None:
    down = api_error(503, "UNAVAILABLE", "overloaded")
    provider, models = make_provider(down, down, down)
    with pytest.raises(LLMUnavailable):
        await provider.generate_text(system="s", prompt="p")
    assert len(models.requests) == 3


async def test_network_error_raises_unavailable() -> None:
    boom = httpx2.ConnectError("connection refused")
    provider, models = make_provider(boom, boom, boom)
    with pytest.raises(LLMUnavailable, match="network"):
        await provider.generate_text(system="s", prompt="p")
    assert len(models.requests) == 3


async def test_timeout_raises_unavailable() -> None:
    provider, models = make_provider(Slow(1), Slow(1), Slow(1), timeout_s=0.01)
    with pytest.raises(LLMUnavailable, match="did not answer"):
        await provider.generate_text(system="s", prompt="p")
    assert len(models.requests) == 3


# --- errors that are not retried -----------------------------------------------


@pytest.mark.parametrize(
    "error",
    [
        api_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key."),
        api_error(403, "PERMISSION_DENIED", "denied"),
        api_error(401, "UNAUTHENTICATED", "bad credentials"),
    ],
)
async def test_bad_key_raises_auth_error_without_retry(error: Exception) -> None:
    provider, models = make_provider(error)
    with pytest.raises(LLMAuthError):
        await provider.generate_text(system="s", prompt="p")
    assert len(models.requests) == 1


async def test_unknown_model_raises_not_configured() -> None:
    provider, models = make_provider(api_error(404, "NOT_FOUND", "model not found"))
    with pytest.raises(LLMNotConfigured, match="gemini-test"):
        await provider.generate_text(system="s", prompt="p")
    assert len(models.requests) == 1


async def test_other_bad_request_raises_general_llm_error() -> None:
    provider, _ = make_provider(api_error(400, "INVALID_ARGUMENT", "schema not supported"))
    with pytest.raises(LLMError) as info:
        await provider.generate_text(system="s", prompt="p")
    assert type(info.value) is LLMError


# --- privacy -------------------------------------------------------------------


async def test_errors_and_logs_never_contain_prompt_or_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="app.llm.gemini")
    outcomes = [
        "my secret answer text",  # invalid JSON (echoes private text)
        "my secret answer text",
        api_error(429, "RESOURCE_EXHAUSTED"),
        api_error(429, "RESOURCE_EXHAUSTED"),
        api_error(429, "RESOURCE_EXHAUSTED"),
    ]
    provider, _ = make_provider(*outcomes)

    messages = []
    for _ in range(2):
        with pytest.raises(LLMError) as info:
            await provider.generate_json(system="s", prompt=PROMPT, schema=Question)
        messages.append(str(info.value))

    assert caplog.records, "expected metadata logs"
    for text in [*messages, caplog.text]:
        assert PROMPT not in text
        assert "my secret answer text" not in text
        assert FAKE_KEY not in text


async def test_retries_can_be_turned_off() -> None:
    models = StubModels([api_error(503, "UNAVAILABLE"), GOOD_JSON])
    client = SimpleNamespace(aio=SimpleNamespace(models=models))
    provider = GeminiProvider(
        api_key=FAKE_KEY, model="gemini-test", client=client, retry_delay_s=0, transient_retries=0
    )
    with pytest.raises(LLMUnavailable):
        await provider.generate_text(system="s", prompt="p")
    assert len(models.requests) == 1
