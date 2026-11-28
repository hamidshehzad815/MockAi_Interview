"""OpenAI-compatible provider (Ollama, LM Studio, OpenAI…) against a mock server."""

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from pydantic import BaseModel

from app.core.config import LLMProviderName, Settings
from app.llm import (
    LLMAuthError,
    LLMError,
    LLMInvalidOutput,
    LLMNotConfigured,
    LLMProvider,
    LLMRateLimited,
    LLMUnavailable,
    OpenAICompatibleProvider,
    get_provider,
)

pytestmark = pytest.mark.anyio

FAKE_KEY = "sk-test-not-a-real-key-123456"
PROMPT = "my private answer about my old manager"


class Reply(BaseModel):
    ok: bool
    note: str = ""


Responder = Callable[[httpx2.Request], httpx2.Response]


def chat(content: str | None, status: int = 200) -> httpx2.Response:
    return httpx2.Response(status, json={"choices": [{"message": {"content": content}}]})


def provider(*responses: httpx2.Response | Responder | Exception, key: str | None = None):
    queue = list(responses)
    requests: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        item = queue.pop(0)
        if isinstance(item, Exception):
            raise item
        return item(request) if callable(item) else item

    p = OpenAICompatibleProvider(
        base_url="http://localhost:11434/v1/",
        model="llama3.2",
        api_key=key,
        retry_delay_s=0,
        transport=httpx2.MockTransport(handle),
    )
    return p, requests


def body(request: httpx2.Request) -> dict[str, Any]:
    return json.loads(request.content)


def test_follows_the_shared_interface_and_hides_the_key() -> None:
    p, _ = provider(key=FAKE_KEY)
    assert isinstance(p, LLMProvider)
    assert p.name == "openai-compatible" and p.base_url == "http://localhost:11434/v1"
    assert FAKE_KEY not in repr(p)


@pytest.mark.parametrize(("url", "model"), [("", "m"), ("http://x", " ")])
def test_needs_an_address_and_a_model(url: str, model: str) -> None:
    with pytest.raises(LLMNotConfigured):
        OpenAICompatibleProvider(base_url=url, model=model)


async def test_json_request_sends_the_schema() -> None:
    p, requests = provider(chat('{"ok": true, "note": "hi"}'), key=FAKE_KEY)
    reply = await p.generate_json(system="Be brief.", prompt=PROMPT, schema=Reply, temperature=0)
    assert reply == Reply(ok=True, note="hi")

    [request] = requests
    assert str(request.url) == "http://localhost:11434/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {FAKE_KEY}"
    sent = body(request)
    assert sent["model"] == "llama3.2" and sent["temperature"] == 0 and sent["stream"] is False
    assert sent["response_format"]["type"] == "json_schema"
    assert sent["response_format"]["json_schema"]["name"] == "Reply"
    assert "ok" in sent["response_format"]["json_schema"]["schema"]["properties"]
    system, user = sent["messages"]
    assert system["role"] == "system" and system["content"].startswith("Be brief.")
    assert "matches this JSON schema" in system["content"]
    assert user == {"role": "user", "content": PROMPT}


async def test_no_key_means_no_authorization_header() -> None:
    p, requests = provider(chat("Hello there."))
    assert await p.generate_text(system="s", prompt="p") == "Hello there."
    assert "authorization" not in requests[0].headers
    assert "response_format" not in body(requests[0])


async def test_servers_without_schema_support_get_json_object() -> None:
    refused = httpx2.Response(400, json={"error": "response_format json_schema not supported"})
    p, requests = provider(refused, chat('{"ok": true}'), chat('{"ok": false}'))
    assert (await p.generate_json(system="s", prompt="p", schema=Reply)).ok
    assert [body(r)["response_format"]["type"] for r in requests] == ["json_schema", "json_object"]
    await p.generate_json(system="s", prompt="p", schema=Reply)  # remembered
    assert body(requests[2])["response_format"]["type"] == "json_object"


async def test_thinking_and_code_fences_are_removed() -> None:
    p, _ = provider(chat('<think>hmm, ok</think>\n```json\n{"ok": true}\n```'))
    assert (await p.generate_json(system="s", prompt="p", schema=Reply)).ok


async def test_invalid_json_is_retried_once() -> None:
    p, requests = provider(chat("not json"), chat('{"ok": true}'))
    assert (await p.generate_json(system="s", prompt="p", schema=Reply)).ok
    p, _ = provider(chat("nope"), chat(""))
    with pytest.raises(LLMInvalidOutput):
        await p.generate_json(system="s", prompt="p", schema=Reply)


async def test_unexpected_shape_is_invalid_output() -> None:
    p, _ = provider(httpx2.Response(200, json={"oops": 1}), httpx2.Response(200, text="<html>"))
    with pytest.raises(LLMInvalidOutput):
        await p.generate_text(system="s", prompt="p")


@pytest.mark.parametrize(
    ("status", "error"),
    [
        (401, LLMAuthError),
        (403, LLMAuthError),
        (404, LLMNotConfigured),
        (400, LLMError),
    ],
)
async def test_errors_are_mapped_without_retry(status: int, error: type[Exception]) -> None:
    p, requests = provider(httpx2.Response(status, json={"error": "nope"}))
    with pytest.raises(error):
        await p.generate_text(system="s", prompt="p")
    assert len(requests) == 1


async def test_ollama_model_not_found_explains_how_to_pull() -> None:
    p, _ = provider(httpx2.Response(404, json={"error": "model 'llama3.2' not found"}))
    with pytest.raises(LLMNotConfigured, match="ollama pull"):
        await p.generate_text(system="s", prompt="p")


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (httpx2.Response(429, json={}), LLMRateLimited),
        (httpx2.Response(503, json={}), LLMUnavailable),
        (httpx2.ConnectError("refused"), LLMUnavailable),
        (httpx2.ReadTimeout("slow"), LLMUnavailable),
    ],
)
async def test_busy_or_unreachable_is_retried_twice(failure: Any, error: type[Exception]) -> None:
    p, requests = provider(failure, failure, failure)
    with pytest.raises(error):
        await p.generate_text(system="s", prompt="p")
    assert len(requests) == 3
    p, _ = provider(failure, chat("ok now"))
    assert await p.generate_text(system="s", prompt="p") == "ok now"


async def test_unreachable_server_message_mentions_ollama() -> None:
    p, _ = provider(*[httpx2.ConnectError("refused")] * 3)
    with pytest.raises(LLMUnavailable, match="Is the server"):
        await p.generate_text(system="s", prompt="p")


async def test_errors_and_logs_never_contain_prompt_answer_or_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG, logger="app.llm")
    secret_reply = httpx2.Response(401, text=f"bad key {FAKE_KEY} for {PROMPT}")
    p, _ = provider(chat(f"echo {PROMPT}"), chat(f"echo {PROMPT}"), secret_reply, key=FAKE_KEY)
    messages = []
    for _ in range(2):
        with pytest.raises(LLMError) as info:
            await p.generate_json(system="s", prompt=PROMPT, schema=Reply)
        messages.append(str(info.value))
    assert caplog.records
    for text in [*messages, caplog.text]:
        assert PROMPT not in text and FAKE_KEY not in text


def test_settings_pick_the_provider() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="openai_compatible",
        openai_model="qwen3:8b",
        openai_api_key="  ",
    )
    assert settings.llm_provider is LLMProviderName.OPENAI_COMPATIBLE
    assert settings.llm_configured and settings.llm_model == "qwen3:8b"
    assert settings.openai_api_key is None  # blank means none
    p = get_provider(settings, timeout_s=5)
    assert isinstance(p, OpenAICompatibleProvider)
    assert p.base_url == "http://localhost:11434/v1"

    missing = Settings(_env_file=None, llm_provider="openai_compatible")
    assert not missing.llm_configured
    with pytest.raises(LLMNotConfigured, match="OPENAI_MODEL"):
        get_provider(missing)
