"""LLM layer: one shared interface, with the provider chosen from settings."""

from app.core.config import LLMProviderName, Settings
from app.llm.base import LLMProvider, validate_json
from app.llm.errors import (
    LLMAuthError,
    LLMError,
    LLMInvalidOutput,
    LLMNotConfigured,
    LLMRateLimited,
    LLMUnavailable,
)
from app.llm.gemini import GeminiProvider
from app.llm.openai_compat import OpenAICompatibleProvider

__all__ = [
    "GeminiProvider",
    "LLMAuthError",
    "LLMError",
    "LLMInvalidOutput",
    "LLMNotConfigured",
    "LLMProvider",
    "LLMRateLimited",
    "LLMUnavailable",
    "OpenAICompatibleProvider",
    "get_provider",
    "validate_json",
]


def get_provider(
    settings: Settings,
    *,
    timeout_s: float | None = None,
    transient_retries: int | None = None,
) -> LLMProvider:
    """Build the provider the settings ask for (`LLM_PROVIDER`: gemini or openai_compatible).

    `timeout_s` / `transient_retries` override the defaults (45 s, 2 retries).
    """
    options: dict[str, float | int] = {}
    if timeout_s is not None:
        options["timeout_s"] = timeout_s
    if transient_retries is not None:
        options["transient_retries"] = transient_retries
    if settings.llm_provider is LLMProviderName.OPENAI_COMPATIBLE:
        key = settings.openai_api_key
        return OpenAICompatibleProvider(
            base_url=settings.openai_base_url,
            model=settings.openai_model,
            api_key=key.get_secret_value() if key else None,
            **options,
        )
    if settings.gemini_api_key is None:
        raise LLMNotConfigured("No Gemini API key is set. Add GEMINI_API_KEY to your .env file.")
    return GeminiProvider(
        api_key=settings.gemini_api_key.get_secret_value(),
        model=settings.gemini_model,
        **options,
    )
