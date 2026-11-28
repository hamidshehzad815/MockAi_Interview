"""OpenAI-compatible provider: any server with the `/chat/completions` API.

That covers Ollama (local, `http://localhost:11434/v1`), LM Studio (local,
`http://localhost:1234/v1`), OpenAI itself and many others. The API key is optional
because local servers don't need one.

Structured output: the JSON schema is sent as `response_format` *and* described in the
system message. Servers that don't support schemas get `json_object` instead (once
detected, for the rest of the run); the answer is always checked against the schema.
"""

import json
import re
from typing import Any

import httpx2

from app.llm.base import T, validate_json
from app.llm.errors import (
    LLMAuthError,
    LLMError,
    LLMInvalidOutput,
    LLMNotConfigured,
    LLMRateLimited,
    LLMUnavailable,
)
from app.llm.retry import DEFAULT_TIMEOUT_S, TRANSIENT_RETRIES, with_retries

NAME = "openai-compatible"
# Reasoning models (e.g. DeepSeek R1, Qwen 3) may think out loud before the answer.
_THINKING = re.compile(r"^\s*<think>.*?</think>\s*", re.DOTALL)
_SCHEMA_HINT = (
    "\n\nReply with a single JSON object only (no other text) that matches this JSON "
    "schema:\n{schema}"
)


class OpenAICompatibleProvider:
    name = NAME

    def __init__(
        self,
        *,
        base_url: str,
        model: str,
        api_key: str | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        retry_delay_s: float = 1.0,
        transient_retries: int = TRANSIENT_RETRIES,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        if not base_url.strip():
            raise LLMNotConfigured("No server address is set. Add OPENAI_BASE_URL to your .env.")
        if not model.strip():
            raise LLMNotConfigured("No model is set. Add OPENAI_MODEL to your .env.")
        self.model = model.strip()
        self.base_url = base_url.strip().rstrip("/")
        self._api_key = (api_key or "").strip() or None
        self._timeout_s = timeout_s
        self._retry_delay_s = retry_delay_s
        self._transient_retries = transient_retries
        self._transport = transport  # tests pass a mock transport
        self._schemas_supported = True

    def __repr__(self) -> str:
        return f"OpenAICompatibleProvider(base_url={self.base_url!r}, model={self.model!r})"

    async def generate_json(
        self, *, system: str, prompt: str, schema: type[T], temperature: float = 0.2
    ) -> T:
        json_schema = schema.model_json_schema()
        system = system + _SCHEMA_HINT.format(schema=json.dumps(json_schema))

        async def send() -> str:
            if self._schemas_supported:
                response_format = {
                    "type": "json_schema",
                    "json_schema": {"name": schema.__name__, "schema": json_schema},
                }
                try:
                    return await self._send(system, prompt, temperature, response_format)
                except _SchemaNotSupported:
                    self._schemas_supported = False
            return await self._send(system, prompt, temperature, {"type": "json_object"})

        return await with_retries(
            send,
            lambda raw: validate_json(raw, schema),
            transient_retries=self._transient_retries,
            retry_delay_s=self._retry_delay_s,
            log_name=f"{NAME} json model={self.model}",
        )

    async def generate_text(self, *, system: str, prompt: str, temperature: float = 0.7) -> str:
        return await with_retries(
            lambda: self._send(system, prompt, temperature, None),
            lambda raw: raw,
            transient_retries=self._transient_retries,
            retry_delay_s=self._retry_delay_s,
            log_name=f"{NAME} text model={self.model}",
        )

    async def _send(
        self,
        system: str,
        prompt: str,
        temperature: float,
        response_format: dict[str, Any] | None,
    ) -> str:
        """One request. Returns the answer text or raises an `LLMError`."""
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "temperature": temperature,
            "stream": False,
        }
        if response_format is not None:
            body["response_format"] = response_format
        headers = {"Authorization": f"Bearer {self._api_key}"} if self._api_key else {}
        try:
            async with httpx2.AsyncClient(
                timeout=self._timeout_s, transport=self._transport
            ) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions", json=body, headers=headers
                )
        except httpx2.TimeoutException as exc:
            raise LLMUnavailable(f"The model did not answer within {self._timeout_s:g}s") from exc
        except httpx2.TransportError as exc:
            raise LLMUnavailable(
                f"Could not reach {self.base_url}. Is the server (for example Ollama) running?"
            ) from exc

        if response.status_code >= 400:
            raise self._error(response, response_format)
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMInvalidOutput("The server's answer had an unexpected shape") from exc
        text = _THINKING.sub("", content or "")
        if not text.strip():
            raise LLMInvalidOutput("The model returned an empty answer")
        return text

    def _error(
        self, response: httpx2.Response, response_format: dict[str, Any] | None
    ) -> Exception:
        code = response.status_code
        message = response.text[:2000].lower()  # only inspected, never shown or logged
        asked_for_schema = response_format is not None and response_format["type"] == "json_schema"
        if (
            code in (400, 422)
            and asked_for_schema
            and "response_format" in message.replace(" ", "_")
        ):
            return _SchemaNotSupported()
        if code in (401, 403):
            return LLMAuthError(
                "The server rejected the API key. Check OPENAI_API_KEY in your .env."
            )
        if code == 404 or (code == 400 and "model" in message and "not found" in message):
            return LLMNotConfigured(
                f"Model '{self.model}' was not found at {self.base_url}. Check OPENAI_MODEL "
                "(for Ollama, run `ollama pull <model>` first)."
            )
        if code == 429:
            return LLMRateLimited("Rate limit or quota reached. Wait a bit and try again.")
        if code >= 500:
            return LLMUnavailable(f"The model server is having problems ({code}). Try again later.")
        return LLMError(f"The model server refused the request ({code})")


class _SchemaNotSupported(LLMError):
    """The server doesn't accept `json_schema`; fall back to `json_object`."""
