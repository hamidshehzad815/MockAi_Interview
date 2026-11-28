"""Error types for LLM calls.

Every provider turns its own errors into one of these, so the rest of the app only
has to handle a few clear cases. Messages are safe to show to the user: they never
contain the API key, the prompt or the model's output.
"""


class LLMError(Exception):
    """Base class for all LLM errors."""


class LLMNotConfigured(LLMError):
    """No API key (or other required setting) is set."""


class LLMAuthError(LLMError):
    """The provider rejected the API key."""


class LLMRateLimited(LLMError):
    """Too many requests, or the quota is used up."""


class LLMUnavailable(LLMError):
    """Network problem, timeout, or the provider is down."""


class LLMInvalidOutput(LLMError):
    """The model's answer was not valid JSON or did not match the expected schema."""
