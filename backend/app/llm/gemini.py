"""Gemini provider (Google's official `google-genai` SDK, native structured output)."""

import asyncio
import importlib
import logging
from collections.abc import Callable
from typing import Any, TypeVar

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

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

logger = logging.getLogger(__name__)

R = TypeVar("R")


def _network_error_types() -> tuple[type[BaseException], ...]:
    """Connection/timeout errors from whichever HTTP library the SDK is using."""
    found: list[type[BaseException]] = []
    for module_name in ("httpx2", "httpx"):
        try:
            found.append(importlib.import_module(module_name).TransportError)
        except (ImportError, AttributeError):
            pass
    return tuple(found)


NETWORK_ERRORS = _network_error_types()


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        retry_delay_s: float = 1.0,
        transient_retries: int = TRANSIENT_RETRIES,
        client: Any = None,
    ) -> None:
        if not api_key.strip():
            raise LLMNotConfigured(
                "No Gemini API key is set. Add GEMINI_API_KEY to your .env file."
            )
        self.model = model
        self._timeout_s = timeout_s
        self._retry_delay_s = retry_delay_s
        self._transient_retries = transient_retries
        # `client` lets tests pass a stand-in; normally we build the real SDK client.
        self._client = client if client is not None else genai.Client(api_key=api_key)

    def __repr__(self) -> str:
        return f"GeminiProvider(model={self.model!r})"  # never show the key

    async def generate_json(
        self, *, system: str, prompt: str, schema: type[T], temperature: float = 0.2
    ) -> T:
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=temperature,
            response_mime_type="application/json",
            response_schema=schema,
        )
        return await self._generate(
            "json", prompt, config, parse=lambda raw: validate_json(raw, schema)
        )

    async def generate_text(self, *, system: str, prompt: str, temperature: float = 0.7) -> str:
        config = types.GenerateContentConfig(system_instruction=system, temperature=temperature)
        return await self._generate("text", prompt, config, parse=lambda raw: raw)

    async def _generate(
        self,
        kind: str,
        prompt: str,
        config: types.GenerateContentConfig,
        parse: Callable[[str], R],
    ) -> R:
        return await with_retries(
            lambda: self._send_once(prompt, config),
            parse,
            transient_retries=self._transient_retries,
            retry_delay_s=self._retry_delay_s,
            log_name=f"gemini {kind} model={self.model}",
        )

    async def _send_once(self, prompt: str, config: types.GenerateContentConfig) -> str:
        """One request to Gemini. Returns the response text or raises an `LLMError`."""
        try:
            response = await asyncio.wait_for(
                self._client.aio.models.generate_content(
                    model=self.model, contents=prompt, config=config
                ),
                timeout=self._timeout_s,
            )
        except TimeoutError as exc:
            raise LLMUnavailable(f"Gemini did not answer within {self._timeout_s:g}s") from exc
        except genai_errors.APIError as exc:
            raise self._map_api_error(exc) from exc
        except NETWORK_ERRORS as exc:
            raise LLMUnavailable("Could not reach Gemini (network problem)") from exc

        text = response.text
        if not text or not text.strip():
            raise LLMInvalidOutput(
                f"Gemini returned an empty answer{self._finish_reason(response)}"
            )
        return text

    def _map_api_error(self, exc: genai_errors.APIError) -> LLMError:
        code = exc.code
        status = exc.status or "error"
        message = (exc.message or "").lower()
        if code in (401, 403) or (code == 400 and "api key" in message):
            return LLMAuthError("Gemini rejected the API key. Check GEMINI_API_KEY in your .env.")
        if code == 404:
            return LLMNotConfigured(
                f"Gemini model '{self.model}' was not found. Check GEMINI_MODEL in your .env."
            )
        if code == 429:
            return LLMRateLimited("Gemini rate limit or quota reached. Wait a bit and try again.")
        if code >= 500:
            return LLMUnavailable(f"Gemini is having problems ({code} {status}). Try again later.")
        return LLMError(f"Gemini refused the request ({code} {status})")

    @staticmethod
    def _finish_reason(response: Any) -> str:
        candidates = getattr(response, "candidates", None) or []
        reason = getattr(candidates[0], "finish_reason", None) if candidates else None
        return f" (finish reason: {getattr(reason, 'name', reason)})" if reason else ""
