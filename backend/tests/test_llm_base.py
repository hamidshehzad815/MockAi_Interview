import pytest
from pydantic import BaseModel

from app.llm.base import LLMProvider, validate_json
from app.llm.errors import (
    LLMAuthError,
    LLMError,
    LLMInvalidOutput,
    LLMNotConfigured,
    LLMRateLimited,
    LLMUnavailable,
)
from app.llm.fake import FakeProvider

pytestmark = pytest.mark.anyio


class Question(BaseModel):
    text: str
    difficulty: int


GOOD_JSON = '{"text": "What is a REST API?", "difficulty": 2}'


# --- validate_json -------------------------------------------------------------


def test_validate_json_accepts_matching_json() -> None:
    q = validate_json(GOOD_JSON, Question)
    assert q == Question(text="What is a REST API?", difficulty=2)


def test_validate_json_strips_markdown_code_block() -> None:
    assert validate_json(f"```json\n{GOOD_JSON}\n```", Question).difficulty == 2
    assert validate_json(f"```\n{GOOD_JSON}\n```", Question).difficulty == 2


@pytest.mark.parametrize(
    "raw",
    [
        "not json at all",
        "",
        '{"text": "missing difficulty"}',
        '{"text": "x", "difficulty": "hard"}',
        '[{"text": "a list", "difficulty": 1}]',
    ],
)
def test_validate_json_rejects_bad_output(raw: str) -> None:
    with pytest.raises(LLMInvalidOutput):
        validate_json(raw, Question)


def test_invalid_output_error_never_contains_the_raw_text() -> None:
    secret_answer = "my private answer about my last job"
    with pytest.raises(LLMInvalidOutput) as info:
        validate_json(f'{{"text": "{secret_answer}"}}', Question)
    assert secret_answer not in str(info.value)
    assert "Question" in str(info.value)


# --- error types ---------------------------------------------------------------


@pytest.mark.parametrize(
    "error", [LLMNotConfigured, LLMAuthError, LLMRateLimited, LLMUnavailable, LLMInvalidOutput]
)
def test_all_errors_share_one_base_class(error: type[Exception]) -> None:
    assert issubclass(error, LLMError)


# --- FakeProvider --------------------------------------------------------------


def test_fake_provider_follows_the_interface() -> None:
    assert isinstance(FakeProvider(), LLMProvider)


async def test_fake_returns_validated_object_from_raw_json() -> None:
    llm = FakeProvider(GOOD_JSON)
    q = await llm.generate_json(system="s", prompt="p", schema=Question)
    assert isinstance(q, Question)
    assert q.difficulty == 2


async def test_fake_accepts_pydantic_object_as_response() -> None:
    llm = FakeProvider(Question(text="Tell me about yourself", difficulty=1))
    q = await llm.generate_json(system="s", prompt="p", schema=Question)
    assert q.text == "Tell me about yourself"


async def test_fake_bad_json_raises_invalid_output() -> None:
    llm = FakeProvider("sorry, I can't do that")
    with pytest.raises(LLMInvalidOutput):
        await llm.generate_json(system="s", prompt="p", schema=Question)


async def test_fake_raises_queued_errors() -> None:
    llm = FakeProvider(LLMRateLimited("quota used up"))
    with pytest.raises(LLMRateLimited):
        await llm.generate_text(system="s", prompt="p")


async def test_fake_returns_responses_in_order_and_records_calls() -> None:
    llm = FakeProvider("Hello, welcome.")
    llm.queue(GOOD_JSON)

    text = await llm.generate_text(system="be neutral", prompt="greet", temperature=0.5)
    q = await llm.generate_json(system="make a question", prompt="topic", schema=Question)

    assert text == "Hello, welcome."
    assert q.difficulty == 2
    assert [c.kind for c in llm.calls] == ["text", "json"]
    assert llm.calls[0].temperature == 0.5
    assert llm.calls[1].schema_name == "Question"
    assert llm.calls[1].temperature == 0.2  # default for JSON


async def test_fake_with_no_responses_left_fails_loudly() -> None:
    with pytest.raises(RuntimeError, match="no prepared response"):
        await FakeProvider().generate_text(system="s", prompt="p")
